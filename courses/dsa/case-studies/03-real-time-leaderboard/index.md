---
title: "Design a real-time leaderboard"
slug: "03-real-time-leaderboard"
number: 3
level: "intermediate"
summary: "Answer 'what is my rank?' and 'who is in the top 10?' over millions of changing scores, with a Fenwick tree over score buckets for ranks, a heap for the top k, and a clear comparison with balanced trees and skip lists."
afterLesson: "19-segment-trees-and-fenwick-trees"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Fenwick, A New Data Structure for Cumulative Frequency Tables (Software: Practice and Experience, 1994)"
    url: "https://doi.org/10.1002/spe.4380240306"
  - title: "Pugh, Skip Lists: A Probabilistic Alternative to Balanced Trees (Communications of the ACM, 1990)"
    url: "https://doi.org/10.1145/78973.78977"
  - title: "Python docs: heapq"
    url: "https://docs.python.org/3/library/heapq.html"
  - title: "Python docs: array"
    url: "https://docs.python.org/3/library/array.html"
  - title: "Redis documentation: Sorted sets"
    url: "https://redis.io/docs/latest/develop/data-types/sorted-sets/"
---

## The problem

A mobile game has 10 million players. After every match, a player's score changes. The home screen shows two things: the top 10 players in the world, and "You are ranked 1,204,377th". Both must reflect the match that just ended, within a second or two.

The obvious approach keeps all players in a list sorted by score. Reading the top 10 is then trivial. But every score change moves one player to a new position, and inserting into the middle of a 10-million-element array shifts millions of entries. At 20,000 score changes per second, that is billions of moves per second. Computing a rank by counting "how many players have a higher score" is just as bad: a full scan of 10 million scores per lookup.

The two questions need different tools:

- **"Who is in the top k?"** only cares about a small, slowly changing set at the top. A **heap** of size k handles it.
- **"What is my rank?"** is a counting question: how many scores are above mine? If scores are integers in a known range, a **Fenwick tree** (binary indexed tree) over score buckets answers it in O(log S) time, where S is the number of possible scores. This builds directly on [Segment trees and Fenwick trees](../../lessons/19-segment-trees-and-fenwick-trees/index.md).

This case study builds both, tests them against brute force, and then compares the design with the usual alternatives: a balanced binary search tree with subtree counts, and a skip list.

## Requirements

### Functional requirements

- `submit(player, score)`: set a player's current score. Scores are integers from 0 to 1,000,000.
- `rank(player)`: the player's position, 1 being the best. Players with equal scores share a rank, and the next rank skips ahead ("1, 2, 2, 4"). This is called **competition ranking**.
- `top()`: the best k players (k = 10 here, often 100 in practice), best first. Ties are broken by lower player ID so the list is stable.
- `score_at(position)`: the score held at a given position, used for "you need 312 more points to reach the top 1,000".

### Non-functional requirements

- A score change is visible to `rank` and `top` within about a second.
- `rank` and `submit` each cost O(log S) or better.
- Memory fits on one machine for the counting structure, so it can be replicated.

### Clarifying questions worth asking

- Can scores go down, or is it "best score ever"? This decides how much work the top-k heap does.
- Are scores integers in a known range? If not, the Fenwick approach needs bucketing (discussed below).
- How should ties rank? Competition ranking, dense ranking ("1, 2, 2, 3"), or earlier-achiever-first?
- One global board, or many (per region, per week, per friend group)?

## Estimates

Illustrative assumptions:

- **10,000,000 players** with a score.
- **20,000 score submissions per second** at peak, for example when many matches end together.
- **50,000 rank lookups per second**, since every profile view shows a rank.
- **10,000 top-k reads per second**.
- Scores are integers in **[0, 1,000,000]**, so **S = 1,000,001 buckets**.

**Fenwick tree memory.** One counter per bucket. With 8-byte integers in a typed array (Python's `array('q')` or a plain array in a compiled language) that is about **8 MB**. A plain Python list of large integers costs more: measured with `tracemalloc`, a list of one million integers above 256 took about 40 MB, because each integer is its own object. Either way, it is tiny, and crucially it does not grow with the number of players.

**Player map memory.** player ID → score. A Python `dict` of one million integer pairs measured about 100 bytes per entry, so 10 million players is about **1 GB**. A compact store (two 4-byte integers per player) is about 80 MB.

**Complexity budget.** log2(1,000,001) ≈ 20. A score change is two Fenwick updates (remove the old score, add the new), about 40 cell writes. A rank lookup is one prefix sum, about 20 cell reads. Total load is roughly 20,000 × 40 + 50,000 × 20 = 1.8 million cell operations per second. That is a light load. Even in pure Python, measured on one machine, one `add` over a million buckets took about 3 µs and one `prefix` about 2.4 µs, so the whole peak load needs roughly a quarter of one core (illustrative; your hardware will differ).

Compare the sorted-array approach: an insert into 10 million 8-byte scores shifts on average half the array, about 40 MB of memory traffic per update. At 20,000 updates per second that is 800 GB per second. Not possible.

## API

The in-process interface:

```python
from typing import Protocol


class LeaderboardAPI(Protocol):
    def submit(self, player: int, score: int) -> None: ...
    def rank(self, player: int) -> int: ...                 # 1 = best, ties share a rank
    def score_at(self, position: int) -> int: ...           # score at a 1-based position
    def top(self) -> list[tuple[int, int]]: ...             # (player, score), best first
```

Over the network, a typical shape is `POST /scores` with `{"player": 81723, "score": 4410, "version": 37}` from trusted game servers only, `GET /leaderboard/top?limit=10`, and `GET /leaderboard/rank/81723` returning `{"rank": 1204377, "score": 4410, "of": 10000000}`.

Two API decisions deserve a sentence each in an interview. First, **only game servers submit scores**, never clients, or the leaderboard fills with forged scores. Second, each submission carries a **per-player version number**, so a delayed, duplicated or reordered message cannot overwrite a newer score. The implementation below omits versions to stay short; the store simply ignores a submission whose version is not newer than the stored one.

## Data model

Five structures, each with a clear job:

1. `scores`: player → current score. The source of truth.
2. `counts`: a Fenwick tree where bucket s holds the number of players whose score is exactly s.
3. `buckets`: score → set of player IDs at that score. Used only to name players when the top-k list is rebuilt.
4. `topk.members`: player → score for the current best k.
5. `topk.heap`: a min-heap of `(score, -player)` pairs. The root is the weakest member, the one to evict when a better player arrives.

Invariants:

- For every score s, bucket s in `counts` equals `len(buckets[s])`, and the total of all buckets equals `len(scores)`.
- Every Fenwick cell i (1-based) holds the sum of the `i & -i` buckets ending at bucket i − 1. This is the standard Fenwick layout.
- `topk.members` holds the best min(k, n) players by (score descending, player ID ascending). Every non-member ranks below every member.
- Every member has a heap entry equal to its current score. The heap may also hold **stale** entries (old scores of current members, or entries for evicted players). A heap entry is valid only if it matches `members`. This is **lazy deletion**: instead of finding and removing an old entry from the middle of a heap, which is O(k), we leave it and skip it when it reaches the root.

```mermaid
flowchart LR
  G["Game servers"] --> SUB["submit"]
  SUB --> SC["scores: player to score"]
  SUB --> FW["Fenwick: count per score"]
  SUB --> BK["buckets: score to players"]
  SUB --> TK["TopK heap"]
  FW --> RK["rank and score_at"]
  TK --> TOP["top"]
  FW --> RB["rebuild top k"]
  BK --> RB
  RB --> TK
```

A submit updates four structures. Reads touch only one: rank and score_at read the Fenwick tree, and top reads the heap's member map. The rebuild path is rare and uses Fenwick descents to find the best scores.

## High-level design

In production, the leaderboard splits into a durable score store and replicated in-memory rank servers. The rank servers are rebuilt from the store on startup and kept current by a stream of score changes.

```mermaid
flowchart LR
  GS["Game servers"] --> API["Score API"]
  API --> DB[("Score store")]
  API --> LOG["Change stream: player, old, new"]
  LOG --> R1["Rank server 1"]
  LOG --> R2["Rank server 2"]
  APP["Game clients"] --> LB["Load balancer"]
  LB --> R1
  LB --> R2
```

Each rank server holds the full Fenwick tree (8 MB) and the top-k heap. Only the player map is large, and the rank servers do not even need it if each change event carries both the old and the new score.

The sequence for one match result:

```mermaid
sequenceDiagram
  participant G as Game server
  participant A as Score API
  participant S as Score store
  participant Q as Change stream
  participant R as Rank server
  participant C as Client
  G->>A: POST score 4410, version 37
  A->>S: write if version is newer
  S-->>A: old score 4100
  A->>Q: player 81723, 4100 to 4410
  Q->>R: apply change
  R->>R: Fenwick add 4100 -1, add 4410 +1
  C->>R: GET rank 81723
  R-->>C: rank 1204377
```

The rank server applies changes in stream order. Because the event carries the old score, applying it is two O(log S) Fenwick updates and one heap offer, with no lookup in a large map.

## Deep dives

### A Fenwick tree over score buckets

A Fenwick tree stores, in cell i, the sum of a block of buckets whose length is the lowest set bit of i. Cell 6 (binary 110) covers 2 buckets, cell 4 (100) covers 4, cell 8 (1000) covers 8. A prefix sum walks down by clearing the lowest set bit; an update walks up by adding it. Both visit at most about log2(S) cells.

```python
class Fenwick:
    """Counts per bucket 0..n-1. add and prefix are O(log n)."""

    def __init__(self, n: int) -> None:
        self.n = n
        self.tree = [0] * (n + 1)              # 1-based internally

    def add(self, i: int, delta: int) -> None:
        i += 1
        while i <= self.n:
            self.tree[i] += delta
            i += i & -i                        # jump to the next range that covers i

    def prefix(self, i: int) -> int:
        """Sum of buckets 0..i inclusive. prefix(-1) == 0."""
        i += 1
        total = 0
        while i > 0:
            total += self.tree[i]
            i -= i & -i                        # drop the lowest set bit
        return total

    def find_kth(self, k: int) -> int:
        """Smallest bucket b with prefix(b) >= k, for 1 <= k <= total. O(log n)."""
        pos, step = 0, 1 << (self.n.bit_length() - 1)
        while step:
            nxt = pos + step
            if nxt <= self.n and self.tree[nxt] < k:
                pos = nxt
                k -= self.tree[nxt]
            step >>= 1
        return pos                             # 1-based pos + 1, minus 1 for 0-based
```

`find_kth` is the reverse question: given a count k, which bucket holds the k-th smallest score? It descends from the largest power of two, skipping whole blocks whose counts are still below k. That is O(log S), with no binary search on top of prefix sums, which would be O(log² S).

The animation uses five players with scores 1, 3, 5, 5 and 7 and buckets 0 to 7. These are the same numbers as the test below.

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

Notice that the rank query reads two cells, not six buckets. With a million buckets it would read about 20 cells instead of a million.

```python
fw = Fenwick(8)
for bucket in [1, 3, 5, 5, 7]:                       # five players' scores
    fw.add(bucket, 1)
assert [fw.prefix(i) for i in range(8)] == [0, 1, 1, 2, 2, 4, 4, 5]
assert fw.tree[1:] == [0, 1, 0, 2, 0, 2, 0, 5]      # the cells in the animation
assert [fw.find_kth(k) for k in range(1, 6)] == [1, 3, 5, 5, 7]
```

**From prefix sums to ranks.** With competition ranking, a player's rank is one more than the number of players with a strictly higher score. The Fenwick tree gives "players with score ≤ s" as `prefix(s)`, so:

`rank = 1 + (total players − prefix(score))`

For the player with score 5 in the example: 1 + (5 − 4) = 2. The other player on 5 also gets rank 2, and the player on 3 gets 1 + (5 − 2) = 4. Ties are handled for free, because tied players share a bucket.

**`score_at` and "players near me".** Position r from the top is position n − r + 1 from the bottom, so `score_at(r) = find_kth(n − r + 1)`. A "you need 312 more points to reach the top 1,000" message is `score_at(1000) − my_score`.

### A heap for the top k

The top-k list changes rarely compared with the number of submissions: most matches move players around the middle of the table. A min-heap of size k keeps the current members with the weakest at the root. A new score enters the top k only if it beats that root.

```python
import heapq


class TopK:
    """The best k players in a min-heap of (score, -player), with lazy deletion."""

    def __init__(self, k: int) -> None:
        self.k = k
        self.heap: list[tuple[int, int]] = []
        self.members: dict[int, int] = {}          # player -> score; the truth

    def _min_key(self) -> tuple[int, int]:
        while self.members.get(-self.heap[0][1]) != self.heap[0][0]:
            heapq.heappop(self.heap)               # stale entry: skip it
        return self.heap[0]

    def offer(self, player: int, old: int | None, score: int) -> bool:
        """Apply one score change. Returns False when the heap cannot decide alone."""
        key = (score, -player)
        if player in self.members:
            full = len(self.members) == self.k
            if full and old is not None and score < old and key < self._min_key():
                return False                       # an outsider may now beat it
            self.members[player] = score
            heapq.heappush(self.heap, key)         # the old entry goes stale
        elif len(self.members) < self.k:
            self.members[player] = score
            heapq.heappush(self.heap, key)
        elif key > self._min_key():
            _, neg = heapq.heappop(self.heap)      # evict the weakest member
            del self.members[-neg]
            self.members[player] = score
            heapq.heappush(self.heap, key)
        if len(self.heap) > 4 * self.k:            # compact stale entries
            self.reset(self.members.items())
        return True

    def reset(self, pairs) -> None:
        self.members = dict(pairs)
        self.heap = [(s, -p) for p, s in self.members.items()]
        heapq.heapify(self.heap)

    def best_first(self) -> list[tuple[int, int]]:
        return sorted(self.members.items(), key=lambda ps: (-ps[1], ps[0]))
```

The three cases in `offer`:

1. **The player is outside the top k.** If the heap is not full, they join. Otherwise compare with the weakest member: if better, evict that member and join; if not, do nothing. The evicted player was weaker than every remaining member, so the invariant holds.
2. **A member's score goes up**, or goes down but stays at or above the weakest member. Update the map and push the new key; the old entry becomes stale.
3. **A member's score falls below the weakest member.** Now some player outside the heap may deserve the place, and the heap has no information about outsiders. `offer` returns `False`, and the leaderboard rebuilds the top k from the Fenwick tree.

Stale entries are skipped in `_min_key`. They also make the heap grow, so when it exceeds 4k entries it is rebuilt from the member map in O(k).

Now the leaderboard that ties it together. `_top_from_buckets` is the rebuild: find the best score with a Fenwick descent, take the lowest player IDs from that bucket, then jump past the whole bucket and repeat.

```python
class Leaderboard:
    """Integer scores 0..max_score. Rank = 1 + number of players with a higher score."""

    def __init__(self, max_score: int, k: int = 10) -> None:
        self.counts = Fenwick(max_score + 1)          # players per score bucket
        self.buckets: dict[int, set[int]] = {}        # score -> player ids
        self.scores: dict[int, int] = {}              # player id -> score
        self.topk = TopK(k)
        self.rebuilds = 0

    def submit(self, player: int, score: int) -> None:
        if not 0 <= score < self.counts.n:
            raise ValueError("score out of range")
        old = self.scores.get(player)
        if old == score:
            return
        if old is not None:
            self.counts.add(old, -1)
            self.buckets[old].discard(player)
        self.counts.add(score, +1)
        self.buckets.setdefault(score, set()).add(player)
        self.scores[player] = score
        if not self.topk.offer(player, old, score):
            self.rebuilds += 1
            self.topk.reset(self._top_from_buckets())

    def rank(self, player: int) -> int:
        """Competition rank, 1 = best; ties share a rank. O(log S)."""
        higher = len(self.scores) - self.counts.prefix(self.scores[player])
        return higher + 1

    def score_at(self, position: int) -> int:
        """Score of the player in 1-based position (1 = best). O(log S)."""
        return self.counts.find_kth(len(self.scores) - position + 1)

    def top(self) -> list[tuple[int, int]]:
        return self.topk.best_first()

    def _top_from_buckets(self) -> list[tuple[int, int]]:
        """Walk down from the best score with Fenwick descents. O(k log S)."""
        out, position = [], 1
        while len(out) < self.topk.k and position <= len(self.scores):
            score = self.score_at(position)
            bucket = self.buckets[score]
            need = self.topk.k - len(out)
            out.extend((p, score) for p in heapq.nsmallest(need, bucket))
            position += len(bucket)
        return out
```

The example reuses the animation's five players with k = 3:

```python
board = Leaderboard(max_score=7, k=3)
for player, score in [(1, 5), (2, 3), (3, 7), (4, 5), (5, 1)]:
    board.submit(player, score)
assert board.rank(3) == 1                       # 7 is the best score
assert board.rank(1) == board.rank(4) == 2      # two players tie on 5
assert board.rank(2) == 4 and board.rank(5) == 5
assert board.score_at(1) == 7 and board.score_at(4) == 3
assert board.top() == [(3, 7), (1, 5), (4, 5)]
board.submit(2, 6)                              # an outsider climbs into the top 3
assert board.top() == [(3, 7), (2, 6), (1, 5)]
board.submit(3, 0)                              # a member falls out: rebuild
assert board.top() == [(2, 6), (1, 5), (4, 5)] and board.rebuilds == 1
```

And a randomised test compares every answer with brute force: rank by counting, top k by sorting. With 40 players and random scores between 0 and 100, scores go down as often as up.

```python
import random


def brute_rank(scores: dict[int, int], player: int) -> int:
    return 1 + sum(1 for s in scores.values() if s > scores[player])


def brute_top(scores: dict[int, int], k: int) -> list[tuple[int, int]]:
    return sorted(scores.items(), key=lambda ps: (-ps[1], ps[0]))[:k]


def random_test(rounds: int = 5_000, seed: int = 11) -> None:
    rng = random.Random(seed)
    board, truth = Leaderboard(max_score=100, k=5), {}
    for _ in range(rounds):
        player = rng.randrange(40)
        truth[player] = rng.randrange(101)
        board.submit(player, truth[player])
        probe = rng.choice(list(truth))
        assert board.rank(probe) == brute_rank(truth, probe)
        assert board.top() == brute_top(truth, 5)
    print("rebuilds:", board.rebuilds, "of", rounds, "updates")


random_test()
```

In this adversarial test, about 11% of updates needed a rebuild, each costing O(k log S). In a "best score ever" game, scores never decrease, so case 3 never happens and the heap never needs the Fenwick tree at all. In games where scores can fall, rebuilds happen only when a top-k member drops out, which is rare when k is small and the population is large.

> [!NOTE]
> The `buckets` map holds a set per score for every player, which in Python costs hundreds of megabytes at 10 million players. A rebuild only needs the buckets near the top. In production, keep player sets only for scores above a threshold, for example the score at position 10,000, and refresh the threshold occasionally.

### Fenwick tree versus a balanced BST or a skip list

The Fenwick tree is not the only way to answer rank queries. The two standard alternatives index the players rather than the scores.

**Order-statistic tree.** A balanced binary search tree (red-black or AVL) keyed by (score, player), where each node also stores the size of its subtree. A rank query walks from the root, adding the size of each left subtree it skips: O(log n) for n players, about 23 levels for 10 million. It works for any comparable key, including floating-point scores and tie-breaks such as "earlier achiever first". Python has no built-in balanced tree; third-party sorted-collection libraries fill the gap with different internal layouts.

**Indexable skip list.** A skip list keeps players in sorted order with several levels of forward links, and each link records how many elements it skips (its **span**). Summing spans along the search path gives the rank in expected O(log n). Redis, for example, implements its sorted sets with a skip list plus a hash table, and documents `ZADD` and `ZRANK` as O(log N).

| | Fenwick over score buckets | Order-statistic tree | Indexable skip list |
|---|---|---|---|
| Rank query | O(log S) | O(log n) | O(log n) expected |
| Update | O(log S), two point updates | O(log n), with rebalancing | O(log n) expected |
| Memory | One counter per possible score; independent of n | One node per player with 2 to 3 pointers and a size | One node per player with on average about 2 links |
| Key type | Bounded integers, or bucketed values | Any comparable key | Any comparable key |
| Tie-break inside equal scores | Not by itself; ties share a rank | Yes, by adding it to the key | Yes, by adding it to the key |
| List players at positions 1 to 100 | Needs extra per-bucket membership | Built in: in-order walk | Built in: walk the bottom level |
| Merge across shards | Add counters cell by cell | Not directly | Not directly |
| Implementation | About 30 lines | Long and error-prone | Moderate; randomised |

The deciding questions are: are scores bounded integers, and do you need to shard? If scores are small integers, the Fenwick tree is smaller and simpler, and because counts are additive, ranks merge across shards by addition. If scores are floats, timestamps or composite keys, or you need exact tie-breaking and name lists at arbitrary positions, a sorted structure over players is the better fit.

```mermaid
flowchart TD
  Q1{"Scores are bounded integers?"} -->|yes| Q2{"Range small enough for one counter each?"}
  Q1 -->|no| Q4{"Need exact rank for everyone?"}
  Q2 -->|yes| F["Fenwick over scores"]
  Q2 -->|no| Q4
  Q4 -->|yes| T["Order-statistic tree or skip list"]
  Q4 -->|no| C["Coarse buckets, approximate rank"]
```

Follow the questions from the top. A million possible scores is small; a trillion is not.

**Unbounded scores.** If scores go up to 10^12, one counter per score is impossible. Options: map the scores that actually occur to dense indices (**coordinate compression**), which works when scores are known in advance; or use coarse buckets, for example 1,000 points wide, giving an exact count of players in higher buckets plus an approximate position inside your own bucket. Many games show "top 3%" rather than an exact rank for most players, and coarse buckets are enough for that.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| End-of-season burst | Submissions spike far above normal | Queue changes in the stream; rank servers apply in batches; reads stay fast |
| Duplicated or reordered events | A player's old score overwrites the new one, or counts drift | Per-player versions checked in the score store; events carry old and new score |
| Replica lag | Two refreshes show different ranks | Show "updated a few seconds ago"; route a player to the same replica |
| Count drift after a bug | Fenwick total no longer equals player count | Periodic rebuild from the store; alert when totals disagree |
| Giant tie bucket | Millions of players on score 0 make rebuilds slow | Rebuild only scans buckets near the top; `nsmallest` takes only k |
| Forged scores | Impossible scores appear at the top | Only trusted servers submit; validate against match data |
| Score out of range | A new game mode allows scores above the bucket limit | Reject and alert; size the range with headroom; or bucket coarsely |

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Fenwick over buckets + top-k heap (our design) | O(log S) rank, tiny memory, mergeable | Integer, bounded scores; extra structure to name players | Games with integer points and huge populations |
| Order-statistic tree or skip list | Any key type, exact tie-breaks, positional lists | Memory grows with players; harder to shard | Arbitrary scores, smaller boards, rich queries |
| Sorted array, re-sorted periodically | Simplest; O(log n) rank by binary search | Stale between re-sorts; each re-sort O(n log n) | Daily or hourly boards where real time is not needed |
| Segment tree over buckets | Range queries beyond sums, such as max | About 2 to 4 times the memory of a Fenwick tree, more code | You also need range max or range assignment |
| Approximate rank (coarse buckets or sampling) | Constant memory, very cheap | Rank only approximate below the top | "Top 5%" displays for most players |

## Evolution

**At 10× (100 million players, 200,000 submissions per second).** The Fenwick tree does not grow at all, because its size depends on the score range, not the player count. The score store and the change stream must scale: partition the store by player ID. Rank servers can still each hold the full Fenwick tree, but applying 200,000 events per second × 40 cell writes is 8 million writes per second, so batch them: sum the deltas for the same bucket over a 100 ms window and apply each bucket once.

**At 100× (many boards).** Real games have many leaderboards: global, per country, per week, per friend group. Per-country and per-week boards are just more Fenwick trees, at 8 MB each. Weekly boards reset by switching to a fresh tree at the boundary. Friend boards are tiny, typically under a few hundred players, so the right structure is simply "load the friends' scores and sort", O(f log f). Using the heavy structure for small boards is a common over-engineering mistake. If the score range per board explodes, move to coarse buckets with exact counts only at the top.

## Interview walkthrough

Usually asked as "design a leaderboard", with a coding portion where you implement the rank structure.

| Minutes | Phase | What to say and do |
|---|---|---|
| 0–4 | Clarify | Can scores fall? Integer range? Tie rules? One board or many? Rank exact for everyone? |
| 4–8 | Estimate | 10 M players; 20,000 submits/s; 50,000 ranks/s; S = 1 M buckets → 8 MB; about 20 steps per operation. |
| 8–12 | Approach | Sorted array fails on updates; scanning fails on ranks. Split: heap for top k, counts per score for rank. |
| 12–25 | Code | Fenwick `add`, `prefix`, `find_kth`; `rank = 1 + n − prefix(score)`; then the top-k heap with lazy deletion. |
| 25–30 | Test | Five players, ties on 5; a member falling out forces a rebuild. Mention a brute-force random test. |
| 30–38 | Compare | Order-statistic tree and skip list: any key type, but memory per player and harder sharding. |
| 38–45 | Scale | Change stream with old and new scores, replicated rank servers, versions, many boards. |

Likely follow-ups:

- **"How do you break ties by who got there first?"** The Fenwick tree cannot tell tied players apart. Either fold the time into the score (for example, score × 2^32 + (max_time − time), with coordinate compression), or switch to an ordered structure keyed by (score, time, player).
- **"What if scores are floats?"** Bucket them (exact counts above, approximate inside a bucket), or compress the distinct values if they are known in advance, or use an order-statistic tree.
- **"Why not just use the heap for ranks too?"** A heap only knows its minimum. Finding the position of an arbitrary element needs a scan, O(n).

## Further reading

- [Fenwick (1994)](https://doi.org/10.1002/spe.4380240306): the original paper on binary indexed trees for cumulative frequency tables.
- [Pugh, Skip Lists (1990)](https://doi.org/10.1145/78973.78977): the probabilistic alternative to balanced trees.
- [Python docs: heapq](https://docs.python.org/3/library/heapq.html): the min-heap functions used for the top-k list, including notes on removing entries.
- [Python docs: array](https://docs.python.org/3/library/array.html): compact typed arrays, which cut a Fenwick tree's memory by several times compared with a list.
- [Redis: Sorted sets](https://redis.io/docs/latest/develop/data-types/sorted-sets/): a production example of rank queries over a skip list, with documented complexities.
