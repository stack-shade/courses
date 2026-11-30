---
title: "Hash maps and sets"
slug: "04-hash-maps-and-sets"
number: 4
module: "foundations"
summary: "How hash tables turn keys into array slots, how chaining and open addressing handle collisions, why load factor drives resizing, and the counting, grouping and lookup patterns they enable."
objectives:
  - "Explain how a hash table works"
  - "Use maps for counting, grouping and lookup"
  - "Know when hashing is the wrong tool"
prerequisites: ["03-arrays-and-strings"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Python docs: Design and History FAQ, how are dictionaries implemented in CPython?"
    url: "https://docs.python.org/3/faq/design.html#how-are-dictionaries-implemented-in-cpython"
  - title: "Python docs: Mapping types, dict"
    url: "https://docs.python.org/3/builtins/stdtypes.html#typesmapping"
  - title: "Python docs: glossary entry for hashable"
    url: "https://docs.python.org/3/glossary.html#term-hashable"
  - title: "Python wiki: TimeComplexity"
    url: "https://wiki.python.org/moin/TimeComplexity"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A service receives a list of 100,000 order amounts and must answer: do any two orders add up exactly to a voucher value? The direct approach checks every pair, about 5 × 10⁹ pair checks. In lesson 2 a quadratic duplicate check on 8,000 items already took about 1.4 seconds on one machine; at 100,000 items the same growth predicts several minutes.

The fast approach makes one pass. For each amount `x`, it asks "have I already seen `target − x`?" and then remembers `x`. If that question costs O(1), the whole job is O(n): about 100,000 lookups, done in milliseconds.

The structure that answers "have I seen this?" and "what value goes with this key?" in O(1) on average is the **hash table**. Python's `dict` and `set` are hash tables. They are behind more interview solutions than any other structure, and behind a large share of real code: caches, indexes, counters, deduplication and joins. Using them well means knowing what makes them fast, and when they stop being fast.

## Mental model

Picture a wall of numbered lockers. To store a coat, you do not search for an empty locker. You feed the owner's name into a fixed formula that produces a locker number, and you put the coat there. To fetch it, you run the same formula on the same name and go straight to that locker.

```mermaid
flowchart LR
    K["key 'apple'"] --> H["hash function"]
    H --> N["big integer"]
    N --> M["mod table size"]
    M --> S["slot index 5"]
    S --> V["value stored in slot 5"]
```

Notice that no step depends on how many keys are already stored. That is why lookups are O(1). The two catches are also visible. First, two different keys can produce the same slot: a **collision**. Second, the table has a fixed number of slots, so when it fills up, it must grow. The rest of this lesson is about handling those two catches.

## How a hash table works

### Hash functions

A **hash function** turns a key into an integer. For a hash table to work it must:

- **Be deterministic.** The same key gives the same hash every time, at least within one run of the program.
- **Agree with equality.** If `a == b`, then `hash(a) == hash(b)`. Otherwise you could store under one key and fail to find it with an equal one.
- **Spread keys out.** Similar keys should land in different slots, so collisions are rare.

The table turns the hash into a slot with `hash(key) mod m`, where `m` is the number of slots. In Python, `hash(12)` is 12, so in an 8-slot table, the key 12 goes to slot 12 mod 8 = 4. Strings are hashed from their characters, with a random per-process salt (since Python 3.3), so `hash("apple")` changes between runs. That salt stops attackers from crafting many strings that collide.

### Hashable keys

Only **hashable** objects can be dict keys or set members. A hashable object's hash never changes during its lifetime. Immutable built-ins (`int`, `str`, `tuple` of hashables, `frozenset`) are hashable. Mutable containers (`list`, `dict`, `set`) are not, because if you changed a list after storing it, its hash would change and it would be stranded in the wrong slot.

```python
seen = {(1, 2), "ab", 42, frozenset({3})}
assert (1, 2) in seen

try:
    bad = {[1, 2]}
except TypeError as exc:
    print("TypeError:", exc)          # unhashable type: 'list'

assert hash(12) == 12                  # small non-negative ints hash to themselves
assert hash("ab") == hash("a" + "b")   # equal keys, equal hashes
print("hashable checks pass")
```

The fix for a list key is to convert it: `tuple(my_list)`, or a canonical string. Lesson patterns below use `tuple(sorted(word))` as a key for exactly this reason.

## Handling collisions

With `n` keys and `m` slots, collisions are certain long before the table is full. With 23 random keys and 365 slots, the chance of at least one collision is already over 50% (the birthday problem). There are two classic families of fixes.

### Separate chaining

Each slot holds a small list (a chain) of the entries that hashed there. Insert appends to the chain. Lookup hashes to the slot, then scans its chain comparing keys.

```anim
{
  "type": "table",
  "title": "Separate chaining with 8 buckets",
  "columns": ["bucket", "chain"],
  "frames": [
    {"rows": [["0", "-"], ["1", "-"], ["2", "-"], ["3", "-"], ["4", "-"], ["5", "-"], ["6", "-"], ["7", "-"]], "caption": "Eight empty buckets. The hash is key mod 8."},
    {"rows": [["0", "-"], ["1", "-"], ["2", "-"], ["3", "-"], ["4", "12"], ["5", "-"], ["6", "-"], ["7", "-"]], "highlight": [[4, 1]], "caption": "12 mod 8 = 4: empty bucket, store it."},
    {"rows": [["0", "-"], ["1", "-"], ["2", "-"], ["3", "-"], ["4", "12"], ["5", "-"], ["6", "-"], ["7", "7"]], "highlight": [[7, 1]], "caption": "7 mod 8 = 7: empty bucket, store it."},
    {"rows": [["0", "-"], ["1", "-"], ["2", "-"], ["3", "-"], ["4", "12 -> 20"], ["5", "-"], ["6", "-"], ["7", "7"]], "highlight": [[4, 1]], "caption": "20 mod 8 = 4: collision, so append to the chain."},
    {"rows": [["0", "-"], ["1", "-"], ["2", "-"], ["3", "-"], ["4", "12 -> 20"], ["5", "-"], ["6", "-"], ["7", "7 -> 15"]], "highlight": [[7, 1]], "caption": "15 mod 8 = 7: collision, so append to the chain."},
    {"rows": [["0", "-"], ["1", "-"], ["2", "-"], ["3", "-"], ["4", "12 -> 20 -> 28"], ["5", "-"], ["6", "-"], ["7", "7 -> 15"]], "highlight": [[4, 1]], "caption": "28 mod 8 = 4: collision, so append to the chain."},
    {"rows": [["0", "-"], ["1", "-"], ["2", "-"], ["3", "-"], ["4", "12 -> 20 -> 28"], ["5", "-"], ["6", "-"], ["7", "7 -> 15"]], "highlightRows": [4], "caption": "Finding 28 scans bucket 4: 12, 20, then 28. Three comparisons."}
  ]
}
```

Notice that 12, 20 and 28 all land in bucket 4 because they agree mod 8. Finding 28 costs three key comparisons, not one. With a good hash, chains stay short: the average chain length is the **load factor** α = n / m, the number of keys per slot. Here α = 5 / 8 = 0.625, but because these keys were chosen to collide, bucket 4 holds 3 of them.

### Open addressing

Every entry lives directly in the slot array; there are no chains. If the home slot is taken, the table **probes** other slots in a fixed order until it finds a free one. The simplest order is **linear probing**: try the next slot, then the next, wrapping around at the end.

```anim
{
  "type": "array",
  "title": "Open addressing with linear probing",
  "frames": [
    {"values": ["-", "-", "-", "-", "-", "-", "-", "-"], "caption": "Eight empty slots. Home slot is key mod 8; on a clash, try the next slot."},
    {"values": ["-", "-", "-", "-", 12, "-", "-", "-"], "pointers": {"home": 4}, "highlight": [4], "caption": "12: home slot 4 is free."},
    {"values": ["-", "-", "-", "-", 12, "-", "-", 7], "pointers": {"home": 7}, "highlight": [7], "caption": "7: home slot 7 is free."},
    {"values": ["-", "-", "-", "-", 12, 20, "-", 7], "pointers": {"home": 4, "put": 5}, "highlight": [5], "caption": "20: home slot 4 is taken, probe 1 step to slot 5."},
    {"values": [15, "-", "-", "-", 12, 20, "-", 7], "pointers": {"home": 7, "put": 0}, "highlight": [0], "caption": "15: home slot 7 is taken, probe 1 step to slot 0."},
    {"values": [15, "-", "-", "-", 12, 20, 28, 7], "pointers": {"home": 4, "put": 6}, "highlight": [6], "caption": "28: home slot 4 is taken, probe 2 steps to slot 6."},
    {"values": [15, "-", "-", "-", 12, 20, 28, 7], "done": [0, 4, 5, 6, 7], "caption": "5 of 8 slots full: load factor 0.625. 28 sits two slots from home."}
  ]
}
```

Notice that 28 ends up two slots from its home because 20 already took slot 5. Runs of occupied slots like 4 to 7 are called **clusters**, and they grow: any key that hashes anywhere into a cluster extends it. Lookup follows the same probe order and stops at the key or at an empty slot. Deletion cannot simply empty a slot, because that would break the probe chain for keys behind it. Tables mark deleted slots with a **tombstone** that lookups skip over and inserts may reuse.

Real open-addressing tables use smarter probe orders to break up clusters. CPython's `dict` uses open addressing with a probe sequence that mixes in higher bits of the hash, rather than plain linear probing. Its `set` is also an open-addressing hash table.

| | Separate chaining | Open addressing |
|---|---|---|
| Where entries live | In per-slot chains | In the slot array itself |
| Load factor can exceed 1 | Yes | No, must stay below 1 |
| Cache behaviour | Pointer chasing into chains | Probes touch nearby memory |
| Deletion | Remove from the chain | Needs tombstones |
| Degrades when | Chains get long | Clusters form as α nears 1 |
| Examples | Java's `HashMap` (chains, with trees for long chains) | CPython `dict` and `set` |

## Load factor and resizing

### Why the table must not get too full

For chaining, an unsuccessful lookup scans a whole chain of average length α. For open addressing it is worse: the cost climbs steeply as the table fills. You can measure this directly by filling a linear-probing table with random home slots and counting how many slots a failed lookup inspects.

```python
import random


def probes_for_miss(load: float, m: int = 1 << 14, trials: int = 10_000, seed: int = 5) -> float:
    """Fill a linear-probing table to `load`, then average the slots a failed lookup inspects."""
    rng = random.Random(seed)
    table = [False] * m
    for _ in range(int(load * m)):
        p = rng.randrange(m)              # random home slot, like a good hash
        while table[p]:
            p = (p + 1) % m               # linear probing
        table[p] = True
    total = 0
    for _ in range(trials):
        p, inspected = rng.randrange(m), 1
        while table[p]:
            p, inspected = (p + 1) % m, inspected + 1
        total += inspected
    return total / trials


results = {load: probes_for_miss(load) for load in (0.25, 0.5, 0.67, 0.75, 0.9)}
for load, avg in results.items():
    print(f"load {load:.2f}: {avg:5.1f} slots per failed lookup")
assert results[0.25] < 2 < results[0.5] < results[0.75] < results[0.9]
```

| Load factor | Slots inspected per failed lookup (this simulation, seed 5) |
|---|---|
| 0.25 | 1.4 |
| 0.50 | 2.5 |
| 0.67 | 5.2 |
| 0.75 | 8.5 |
| 0.90 | 46.8 |

Notice the jump between 0.75 and 0.9. These results match the classic estimate for linear probing, about ½(1 + 1/(1 − α)²), which gives 2.5 at α = 0.5 and 50.5 at α = 0.9. Keeping α low keeps lookups at a handful of probes.

### Resizing keeps operations O(1) amortised

So hash tables watch their load factor. When it crosses a threshold, the table allocates a bigger slot array, typically about double, and **rehashes** every entry into it, because `hash mod m` changes when `m` changes. That rehash costs O(n), exactly like a dynamic array's copy. Because the size grows geometrically, the same argument from lessons 2 and 3 applies: insertion is O(1) amortised.

```mermaid
flowchart TD
    I["insert key"] --> F{"load factor over limit?"}
    F -->|no| P["hash, probe, store: O(1) average"]
    F -->|yes| R["allocate about 2x slots"]
    R --> RH["rehash every entry: O(n)"]
    RH --> P
```

Notice that the O(n) branch runs rarely, after a number of inserts proportional to the table size. CPython's dict resizes before its slot table is more than about two-thirds full; that threshold is an implementation detail.

### Average versus worst case

All the O(1) claims are **average case**, assuming the hash spreads keys well. If every key lands in the same slot, a lookup must scan all of them: O(n). That happens with a bad hash function, or with an attacker who knows your hash and picks colliding keys, which is why Python salts string hashes. In interviews, say "O(1) average, O(n) worst case".

| Operation | `dict` / `set` average | Worst case |
|---|---|---|
| `key in d`, `d[key]`, `x in s` | O(1) | O(n) |
| `d[key] = v`, `s.add(x)` | O(1) amortised | O(n) |
| `del d[key]`, `s.discard(x)` | O(1) | O(n) |
| Iterate all entries | O(n) | O(n) |
| `s & t` (intersection) | O(min(len(s), len(t))) | O(len(s) · len(t)) |

## Patterns: counting, grouping and lookup

Three patterns cover most hash map problems.

```mermaid
flowchart TD
    Q{"What do you need per key?"} --> C["How many times"]
    Q --> G["Which items share it"]
    Q --> L["Have I seen it, and where"]
    C --> C1["Counter or dict of ints"]
    G --> G1["defaultdict of lists, keyed by a signature"]
    L --> L1["set, or dict of value to index"]
```

Notice that the work is in choosing the key. For grouping, the key is a **signature** that equal-group items share, such as the sorted letters of a word.

```python
from collections import Counter, defaultdict


def most_common_word(words: list[str]) -> str:
    """Counting. Time O(n) average, space O(u) for u distinct words."""
    return Counter(words).most_common(1)[0][0]


def group_anagrams(words: list[str]) -> list[list[str]]:
    """Grouping by signature. Time O(n * L log L) for words of length L, space O(n * L)."""
    groups: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for w in words:
        groups[tuple(sorted(w))].append(w)
    return list(groups.values())


def first_repeat(items: list[int]) -> int | None:
    """Lookup with a seen-set. Time O(n) average, space O(n)."""
    seen = set()
    for x in items:
        if x in seen:
            return x
        seen.add(x)
    return None


assert most_common_word(["a", "b", "a", "c", "a"]) == "a"
assert sorted(map(sorted, group_anagrams(["eat", "tea", "tan", "ate", "nat", "bat"]))) == \
    [["ate", "eat", "tea"], ["bat"], ["nat", "tan"]]
assert first_repeat([4, 1, 3, 1, 4]) == 1
assert first_repeat([]) is None
print("pattern checks pass")
```

For anagram grouping with lowercase letters only, a 26-entry count tuple is an alternative signature that costs O(L) per word instead of O(L log L).

### When hashing is the wrong tool

- **You need order or ranges.** "All keys between 100 and 200" or "the next larger key" needs a sorted structure (a sorted list with `bisect`, or a balanced tree), not a hash table.
- **Keys are small integers in a known range.** Counting lowercase letters? A list of 26 counts is faster and smaller than a dict.
- **Memory is tight.** Hash tables keep spare slots to stay fast, so they use noticeably more memory than a plain list of the same items.
- **You need a stable, meaningful iteration order.** A `dict` iterates in insertion order (guaranteed since Python 3.7), but a `set` has no defined order.
- **Keys are mutable.** Convert them to an immutable form first, or rethink the key.

## Worked example

**Problem: two-sum.** Given a list of integers `nums` and an integer `target`, return the indices of two different positions whose values add up to `target`. Assume exactly one answer exists. Example: `nums = [3, 9, 12, 5, 11]`, `target = 20` gives `[1, 4]`, because 9 + 11 = 20. Sizes up to 10⁵.

**Brute force.** Check every pair `i < j`. Time O(n²), space O(1). For 10⁵ items that is about 5 × 10⁹ checks.

**Find the waste.** For each `i`, the inner loop searches for one specific value, `target − nums[i]`. Searching is the waste. Two ways to make search cheap:

- **Sort, then two pointers.** Sort `(value, index)` pairs. Put one pointer at each end. If the sum is too small, move the left pointer right; if too large, move the right pointer left. Time O(n log n) for the sort, space O(n) for the pairs. Lesson 6 proves why this is safe.
- **Hash map of value to index.** Scan once. For each `x` at index `i`, check whether `target − x` is already in the map. If yes, done. If not, store `x → i`. Time O(n) average, space O(n).

```anim
{
  "type": "array",
  "title": "Two-sum with a value-to-index map",
  "frames": [
    {"values": [3, 9, 12, 5, 11], "caption": "Find two indices whose values sum to 20. The map starts empty."},
    {"values": [3, 9, 12, 5, 11], "pointers": {"i": 0}, "highlight": [0], "done": [], "caption": "3 needs 17, not in map. Store 3 -> 0. Map: {3: 0}."},
    {"values": [3, 9, 12, 5, 11], "pointers": {"i": 1}, "highlight": [1], "done": [0], "caption": "9 needs 11, not in map. Store 9 -> 1. Map: {3: 0, 9: 1}."},
    {"values": [3, 9, 12, 5, 11], "pointers": {"i": 2}, "highlight": [2], "done": [0, 1], "caption": "12 needs 8, not in map. Store 12 -> 2. Map: {3: 0, 9: 1, 12: 2}."},
    {"values": [3, 9, 12, 5, 11], "pointers": {"i": 3}, "highlight": [3], "done": [0, 1, 2], "caption": "5 needs 15, not in map. Store 5 -> 3. Map: {3: 0, 9: 1, 12: 2, 5: 3}."},
    {"values": [3, 9, 12, 5, 11], "pointers": {"i": 4, "pair": 1}, "highlight": [4, 1], "caption": "11 needs 9. The map has 9 at index 1. Answer [1, 4]."}
  ]
}
```

Notice the order inside each step: look up the complement *before* storing the current value. That stops an item from pairing with itself, such as using 10 twice when `target` is 20 and 10 appears once.

```python
import random


def two_sum_brute(nums: list[int], target: int) -> list[int] | None:
    """Time O(n^2), space O(1)."""
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] + nums[j] == target:
                return [i, j]
    return None


def two_sum_sorted(nums: list[int], target: int) -> list[int] | None:
    """Sort with indices, then two pointers. Time O(n log n), space O(n)."""
    pairs = sorted((v, i) for i, v in enumerate(nums))
    lo, hi = 0, len(pairs) - 1
    while lo < hi:
        s = pairs[lo][0] + pairs[hi][0]
        if s == target:
            return sorted([pairs[lo][1], pairs[hi][1]])
        if s < target:
            lo += 1
        else:
            hi -= 1
    return None


def two_sum_map(nums: list[int], target: int) -> list[int] | None:
    """One pass with value -> index map. Time O(n) average, space O(n)."""
    index_of: dict[int, int] = {}
    for i, x in enumerate(nums):
        need = target - x
        if need in index_of:              # check first...
            return [index_of[need], i]
        index_of[x] = i                   # ...then store
    return None


assert two_sum_map([3, 9, 12, 5, 11], 20) == [1, 4]
assert two_sum_map([10, 4, 10], 20) == [0, 2]      # duplicates are fine
assert two_sum_map([10, 4], 20) is None            # 10 must not pair with itself
assert two_sum_map([], 5) is None

rng = random.Random(11)
for _ in range(3000):
    nums = [rng.randint(-6, 6) for _ in range(rng.randint(0, 7))]
    t = rng.randint(-8, 8)
    want = two_sum_brute(nums, t)
    for f in (two_sum_sorted, two_sum_map):
        got = f(nums, t)
        if want is None:
            assert got is None, (f.__name__, nums, t)
        else:                                       # any valid pair is accepted
            i, j = got
            assert i != j and nums[i] + nums[j] == t, (f.__name__, nums, t)
print("two-sum versions agree")
```

The stress test accepts any valid pair, because when several pairs work, different correct algorithms may return different ones. Deciding what "agree" means is part of writing a good oracle.

| Approach | Time | Extra space | Checks or lookups for n = 10⁵ |
|---|---|---|---|
| All pairs | O(n²) | O(1) | about 5 × 10⁹ |
| Sort plus two pointers | O(n log n) | O(n) | about 1.7 × 10⁶ comparisons to sort, then up to 10⁵ steps |
| Hash map | O(n) average | O(n) | up to 10⁵ lookups and inserts |

If the interviewer adds "the input is already sorted, use O(1) extra space", the two-pointer version without the index pairs wins. If they say "return all pairs", the map stores counts or lists of indices instead.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `dict` / `set` (hash table) | O(1) average lookup, insert, delete | Extra memory; no order or range queries; O(n) worst case | Membership, counting, grouping, joins |
| Sorted list plus `bisect` | Order and range queries, compact | O(log n) search, O(n) insert | Mostly reads with range or nearest queries |
| Plain list of counts | Fastest, smallest | Keys must be small integers in a range | Letters, digits, bounded IDs |
| Chaining | Simple deletion, tolerates α above 1 | Pointer chasing, extra allocations | Teaching, some library maps |
| Open addressing | Compact, cache-friendly | Tombstones, sharp slowdown near full | Most high-performance tables, CPython |

Failure modes and common bugs:

- **Mutation while iterating.** Adding or deleting dict keys inside `for k in d:` raises `RuntimeError: dictionary changed size during iteration`. Iterate over `list(d)` or build a new dict.
- **Mutating a key after insertion.** A custom object whose hash depends on mutable fields gets stranded in the wrong slot. Keep keys immutable.
- **`__eq__` without `__hash__`.** In Python, defining `__eq__` on a class without `__hash__` makes instances unhashable. Define both, consistently.
- **Off-by-one in two-sum.** Storing before checking lets an element pair with itself.
- **`KeyError` on missing keys.** `d[k] += 1` fails for a new `k`. Use `d.get(k, 0) + 1`, `defaultdict(int)` or `Counter`.
- **Adversarial inputs.** Many colliding keys turn O(1) into O(n). Python salts `str` hashes for this reason; integer keys are not salted.

## Common mistakes

- **Using a list for membership tests:** `x in some_list` is O(n), so a loop of lookups is O(n²). Build a set once.
- **Assuming a set keeps insertion order:** `dict` does, `set` does not. Sort the output or use a dict when order matters.
- **Using a list as a key:** it raises `TypeError: unhashable type`. Convert to a tuple or a string signature.
- **Forgetting the worst case:** quoting O(1) without "average" hides the O(n) collision case. Say both.
- **Hashing when the key range is tiny:** a dict of 26 letters is slower and larger than a 26-item list. Use an array of counts.
- **Changing a dict while looping over it:** it raises `RuntimeError`. Loop over a copy of the keys.

## In an interview

Hash maps are the most common way to turn an O(n²) brute force into O(n).

**Pattern cues.** "Find a pair or complement" (two-sum, pairs with a difference `k`), "count occurrences", "most frequent", "group items that are equivalent" (anagrams, same digits), "first repeated" or "first unique", "seen before?", "deduplicate", "map IDs to records". If the brute force has an inner loop that *searches* for a specific value, a hash map can probably replace it.

**How to talk through it.** Name what goes in the map: "a map from value to its index". Say what you check and in which order: "for each element, check the complement first, then store the element". State "O(n) time on average and O(n) extra space", and offer the trade-off: "if memory matters and I can sort, two pointers uses O(1) extra space with O(n log n) time".

Likely follow-ups:

- **"How does a dict achieve O(1)?"** The key's hash picks a slot directly; collisions are handled by probing; the table resizes to keep its load factor low, so lookups inspect only a few slots on average.
- **"What is the worst case and when does it happen?"** O(n) per operation when many keys collide, from a poor hash or crafted input.
- **"What if the data does not fit in memory?"** Partition keys by hash into files, then process each partition with an in-memory map, or sort externally and merge.

## Practice

1. Given two strings, decide whether one is an anagram of the other. Give two solutions with their complexity.

> [!TIP]
> **Answer:** Compare `Counter(s) == Counter(t)`: O(n) time on average, O(k) space for `k` distinct characters. Or compare `sorted(s) == sorted(t)`: O(n log n) time, O(n) space. For lowercase letters only, a 26-entry count list gives O(n) time and O(1) extra space.

2. A chaining hash table has 1,000 buckets and holds 3,000 keys with a good hash function. What is the load factor, and roughly how many key comparisons does a failed lookup make?

> [!TIP]
> **Answer:** α = 3,000 / 1,000 = 3. A failed lookup scans one whole chain, which averages 3 keys, so about 3 comparisons plus computing the hash. An open-addressing table cannot hold this many keys at all, since its load factor must stay below 1.

3. Find the length of the longest run of consecutive integers in an unsorted list, such as `[100, 4, 200, 1, 3, 2]` giving 4 (for 1, 2, 3, 4), in O(n) time.

> [!TIP]
> **Answer:** Put all values in a set. For each value `x` where `x − 1` is not in the set, `x` starts a run: count upward while `x + 1`, `x + 2`, … are in the set. Each value is visited as part of exactly one run, so the total work is O(n) on average, with O(n) space. Sorting first would give O(n log n).

## Recap

- A hash table turns a key into a slot with `hash(key) mod m`, so lookups skip searching.
- Keys must be hashable: equal keys need equal hashes, and hashes must not change.
- Collisions are handled by chaining (lists per slot) or open addressing (probe other slots).
- Load factor α = n / m drives cost; tables resize and rehash to keep it low, so inserts are O(1) amortised.
- Python's `dict` and `set` are open-addressing hash tables: O(1) average, O(n) worst case.
- Core patterns: counting, grouping by a signature, and complement lookup.
- Use sorted structures for order and ranges, and plain arrays for small integer keys.

## Further reading

- [Python docs: How are dictionaries implemented in CPython?](https://docs.python.org/3/faq/design.html#how-are-dictionaries-implemented-in-cpython): the official short description of dicts as resizable hash tables.
- [Python docs: dict](https://docs.python.org/3/builtins/stdtypes.html#typesmapping): the full dict API, including the insertion-order guarantee.
- [Python docs: hashable](https://docs.python.org/3/glossary.html#term-hashable): the exact rules for which objects can be keys.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the hash tables chapter analyses chaining, open addressing and expected probe counts.
- [MIT OpenCourseWare 6.006](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on hashing and the set interface.
