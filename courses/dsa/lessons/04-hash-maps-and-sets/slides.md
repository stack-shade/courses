---
title: "Hash maps and sets"
subtitle: "Module 1: Foundations"
---

<!-- layout: title -->
# Hash maps and sets
Turn "search for it" into "go straight to it".

???
Hash tables are behind Python's dict and set, and behind more fast solutions than any other structure. In this lesson we see how they work, what makes them slow, and the three patterns that use them.

---

<!-- layout: numbers -->
# Pairs that hit a target
- **100,000** order amounts
- **5 × 10⁹** pair checks by brute force
- **10⁵** lookups with a hash map

???
To find two amounts that add to a voucher value, the brute force checks every pair. If asking "have I seen the complement?" costs constant time, one pass is enough. That lookup is what a hash table gives us.

---

<!-- layout: diagram -->
# From key to slot
```mermaid
flowchart LR
    K["key"] --> H["hash()"]
    H --> M["mod table size"]
    M --> S["slot index"]
    S --> V["value"]
```
No step depends on how many keys are stored.

???
Think of lockers numbered by a formula on the owner's name. Run the same formula to store and to fetch. Because the work does not depend on the number of keys, lookups are constant time on average. The catches are collisions and filling up.

---

<!-- layout: bullets -->
# What a hash function must do
- Same key, same hash, every time
- If `a == b` then `hash(a) == hash(b)`
- Spread similar keys across slots
- Keys must be **hashable**: lists are not

???
Equality and hashing must agree, or you could store under one key and miss with an equal one. Mutable containers like lists cannot be keys, because changing them would change their hash. Convert to a tuple instead.

---

<!-- layout: anim -->
# Separate chaining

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

Each bucket holds a chain of colliding keys.

???
With hash equal to key mod eight, twelve, twenty and twenty-eight all land in bucket four, and seven and fifteen in bucket seven. Each collision appends to the chain. Finding twenty-eight means scanning three entries in bucket four.

---

<!-- layout: anim -->
# Open addressing with linear probing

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

On a clash, try the next slot.

???
Here every key lives in the slot array. Twenty finds slot four taken and moves to five. Fifteen wraps around from seven to zero. Twenty-eight probes past four and five to land in six. Occupied runs like four to seven are clusters, and they slow lookups down.

---

<!-- layout: compare -->
# Chaining versus open addressing
## Chaining
- Lists hang off each slot
- Load factor can exceed 1
- Simple deletion
## Open addressing
- Entries live in the array
- Load factor must stay below 1
- Deletes need **tombstones**

???
Both are valid designs. Open addressing is compact and cache friendly, which is why CPython's dict and set use it, with a smarter probe order than plain linear probing. Chaining tolerates high load but chases pointers.

---

<!-- layout: numbers -->
# Load factor drives cost
- **α = n / m** keys per slot
- **2.5** slots per failed lookup at α = 0.5
- **8.5** slots at α = 0.75
- **46.8** slots at α = 0.9

???
These numbers come from a simulation of linear probing in the lesson. Cost grows slowly at first and then explodes as the table fills. That is why tables resize long before they are full.

---

<!-- layout: diagram -->
# Resizing keeps inserts O(1) amortised
```mermaid
flowchart TD
    I["insert"] --> F{"Too full?"}
    F -->|no| P["store: O(1) average"]
    F -->|yes| R["about 2x slots"]
    R --> RH["rehash all: O(n)"]
    RH --> P
```

???
When the load factor crosses a limit, the table allocates more slots and rehashes every key, since the slot depends on the table size. That costs linear time, but it happens rarely, after a number of inserts proportional to the size. Same argument as dynamic arrays: amortised constant.

---

<!-- layout: statement -->
# O(1) average, O(n) worst case
If every key collides, a lookup scans them all.

???
All the constant-time claims assume the hash spreads keys well. A bad hash or an attacker who crafts colliding keys can make every operation linear. Python salts string hashes per process to defend against that. Always say average and worst case.

---

<!-- layout: bullets -->
# Three patterns
- **Counting**: `Counter` or a dict of ints
- **Grouping**: `defaultdict(list)` keyed by a signature
- **Lookup**: a set, or a dict of value to index
- The hard part is choosing the key

???
Counting answers how many. Grouping answers which items belong together, using a signature such as the sorted letters of a word. Lookup answers have I seen it and where. Most hash map problems are one of these three.

---

<!-- layout: section -->
# Worked example: two-sum
From O(n²) to O(n) with a value-to-index map.

???
Given numbers and a target, return two indices whose values add up to the target. The brute force checks every pair. The inner loop searches for one specific value, and searching is what hashing removes.

---

<!-- layout: anim -->
# Two-sum in one pass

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

Check the complement first, then store.

???
For each number we compute what it needs. Three needs seventeen, nine needs eleven, twelve needs eight, five needs fifteen, and none are in the map yet, so we store each one. Eleven needs nine, which is stored at index one, so the answer is one and four.

---

<!-- layout: code -->
# Two-sum with a map
```python
def two_sum(nums, target):
    """O(n) average time, O(n) space."""
    index_of = {}
    for i, x in enumerate(nums):
        need = target - x
        if need in index_of:
            return [index_of[need], i]
        index_of[x] = i
    return None
```

???
Looking up before storing means an element can never pair with itself. Duplicates still work, because the earlier copy is already in the map when the later one arrives. If memory matters and sorting is allowed, two pointers trade space for an n log n sort.

---

<!-- layout: bullets -->
# When hashing is the wrong tool
- Need **order or ranges**: sorted list plus `bisect`
- Keys are **small integers**: a plain count list
- **Memory** is tight: tables keep spare slots
- Need a defined order: `set` has none

???
Hash tables answer exact-match questions. They cannot answer what is the next larger key, or which keys fall in a range. For tiny key ranges like letters, an array of counts is faster and smaller.

---

<!-- layout: quiz -->
# You loop `for k in d:` and delete some keys. What happens?
- The deleted keys are skipped safely
- RuntimeError: dictionary changed size during iteration (correct)
- The loop runs forever

???
Python detects that the dictionary changed size during iteration and raises an error. Iterate over a copy of the keys with list of d, or build a new dictionary with the keys you want to keep.

---

<!-- layout: recap -->
# Recap
- Hash, then mod table size, gives a slot directly
- Collisions: **chaining** or **open addressing**
- Keep load factor low; resize and rehash geometrically
- `dict` and `set`: O(1) average, O(n) worst case
- Count, group, look up; use sorted structures for ranges

???
You can now explain how a hash table works and pick it for counting, grouping and lookup. Next lesson we cover recursion: base cases, the call stack and recursion trees.
