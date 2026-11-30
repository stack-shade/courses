---
title: "Tries"
slug: "18-tries"
number: 18
module: "trees"
summary: "Prefix trees for autocomplete, word search and prefix counting, and when a hash set is the better tool."
objectives:
  - "Implement a trie with insert, search and prefix queries"
  - "Solve prefix, autocomplete and wildcard word search problems"
  - "Weigh tries against hash sets and sorted lists on time and memory"
prerequisites: ["04-hash-maps-and-sets", "16-binary-trees-and-traversals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Fredkin, Trie Memory, Communications of the ACM 3(9), 1960"
    url: "https://doi.org/10.1145/367390.367400"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python documentation: sys.getsizeof"
    url: "https://docs.python.org/3/library/sys.html#sys.getsizeof"
---

## Why this matters

A shop's search box suggests product names as you type. The catalogue has 500,000 names. When the user has typed "ca", the box must show matches within a few milliseconds, and it must do it again after every keystroke.

The obvious approach checks every name with `name.startswith("ca")`. That is 500,000 string comparisons per keystroke. A user typing a 10-letter query triggers 5 million comparisons, and a thousand users typing at once multiply that again.

A hash set does not help. It can tell you whether "camera" is a product in O(1), but it has no idea which products *start with* "ca", because hashing scatters similar strings to unrelated buckets.

A **trie** (also called a **prefix tree**) stores the names so that all words sharing a prefix share the same path from the root. Finding the "ca" region takes 2 steps, one per typed character, no matter how big the catalogue is. Then you only look at the words that actually match. Edward Fredkin described the structure in 1960 and named it after re*trie*val.

## Mental model

Picture a tree where each edge is labelled with one character. Spelling a word means walking down from the root, one edge per character. A flag on a node marks "a word ends here".

```mermaid
flowchart TD
    R["root"] -->|"c"| C["c"]
    R -->|"d"| D["d"]
    C -->|"a"| CA["ca"]
    CA -->|"r"| CAR["car (end)"]
    CA -->|"t"| CAT["cat (end)"]
    CAR -->|"t"| CART["cart (end)"]
    D -->|"o"| DO["do"]
    DO -->|"g"| DOG["dog (end)"]
```

Notice three things. The words car, cart and cat store the prefix "ca" only once. A node's position, not its contents, tells you which prefix it represents. And "car" is a word while "ca" is not, even though both are paths: the end flag is what separates a stored word from a mere prefix.

The cost of every operation depends on the length of the word, L, not on the number of words stored, n. That is the key difference from a BST, where you pay O(log n) comparisons and each comparison can cost up to O(L) for strings.

## Building a trie

Each node holds a map from character to child node and a boolean end flag. In Python, a dict works for any alphabet: letters, digits or Unicode. `__slots__` stops Python from giving every node its own attribute dict, which saves memory when you have millions of nodes.

```python
class TrieNode:
    __slots__ = ("children", "end")

    def __init__(self):
        self.children = {}   # char -> TrieNode
        self.end = False     # True if a word ends here


class Trie:
    def __init__(self):
        self.root = TrieNode()

    def insert(self, word: str) -> None:
        node = self.root
        for ch in word:
            if ch not in node.children:
                node.children[ch] = TrieNode()
            node = node.children[ch]
        node.end = True

    def _walk(self, s: str):
        """Return the node for prefix s, or None if the path breaks."""
        node = self.root
        for ch in s:
            node = node.children.get(ch)
            if node is None:
                return None
        return node

    def search(self, word: str) -> bool:
        node = self._walk(word)
        return node is not None and node.end

    def starts_with(self, prefix: str) -> bool:
        return self._walk(prefix) is not None


t = Trie()
for w in ["car", "cat", "dog", "cart"]:
    t.insert(w)
assert t.search("car") and t.search("cart") and not t.search("ca")
assert t.starts_with("ca") and not t.starts_with("cow")
```

| Operation | Time | Extra space |
|---|---|---|
| insert(word) | O(L) | O(L) new nodes in the worst case |
| search(word) | O(L) | O(1) |
| starts_with(prefix) | O(P) for prefix length P | O(1) |
| Whole trie | O(total characters) to build | O(total characters) nodes in the worst case |

Each step is one dict lookup, which is O(1) on average. Here is the insert of "cart" into a trie that already holds car, cat and dog:

```anim
{
  "type": "graph",
  "title": "Trie insert: cart",
  "nodes": [
    {"id": "troot", "label": "root", "col": 2, "row": 0},
    {"id": "tc", "label": "c", "col": 1, "row": 1},
    {"id": "tca", "label": "a", "col": 1, "row": 2},
    {"id": "tcar", "label": "r", "col": 0, "row": 3},
    {"id": "tcat", "label": "t", "col": 2, "row": 3},
    {"id": "tcart", "label": "t", "col": 0, "row": 4},
    {"id": "td", "label": "d", "col": 4, "row": 1},
    {"id": "tdo", "label": "o", "col": 4, "row": 2},
    {"id": "tdog", "label": "g", "col": 4, "row": 3}
  ],
  "edges": [
    {"from": "troot", "to": "tc", "label": "c"},
    {"from": "tc", "to": "tca", "label": "a"},
    {"from": "tca", "to": "tcar", "label": "r"},
    {"from": "tca", "to": "tcat", "label": "t"},
    {"from": "tcar", "to": "tcart", "label": "t"},
    {"from": "troot", "to": "td", "label": "d"},
    {"from": "td", "to": "tdo", "label": "o"},
    {"from": "tdo", "to": "tdog", "label": "g"}
  ],
  "frames": [
    {"active": ["troot"], "muted": ["tcart"], "status": {"tcar": "end", "tcat": "end", "tdog": "end", "tcart": "not yet"}, "caption": "Trie holds car, cat and dog. Insert cart. The faded box is not created yet."},
    {"active": ["tc"], "edges": [["troot", "tc"]], "muted": ["tcart"], "status": {"tcar": "end", "tcat": "end", "tdog": "end", "tcart": "not yet"}, "caption": "Child 'c' exists. Follow it, no new node."},
    {"active": ["tca"], "edges": [["tc", "tca"]], "muted": ["tcart"], "status": {"tcar": "end", "tcat": "end", "tdog": "end", "tcart": "not yet"}, "caption": "Child 'a' exists. Follow it, no new node."},
    {"active": ["tcar"], "edges": [["tca", "tcar"]], "muted": ["tcart"], "status": {"tcar": "end", "tcat": "end", "tdog": "end", "tcart": "not yet"}, "caption": "Child 'r' exists. Follow it, no new node."},
    {"active": ["tcart"], "edges": [["tcar", "tcart"]], "status": {"tcar": "end", "tcat": "end", "tdog": "end"}, "caption": "No child 't' under car. Create one node."},
    {"active": ["tcart"], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end"}, "caption": "Mark the last node as a word end. Cost: 4 steps, one per character."}
  ]
}
```

Notice that the first three steps create nothing. Only the "t" under "car" is new, and the last step just sets a flag. Words that share long prefixes cost very little to add.

Search walks the same way but never creates nodes. It can fail in two different ways:

```anim
{
  "type": "graph",
  "title": "Trie search: 'ca' then 'cow'",
  "nodes": [
    {"id": "troot", "label": "root", "col": 2, "row": 0},
    {"id": "tc", "label": "c", "col": 1, "row": 1},
    {"id": "tca", "label": "a", "col": 1, "row": 2},
    {"id": "tcar", "label": "r", "col": 0, "row": 3},
    {"id": "tcat", "label": "t", "col": 2, "row": 3},
    {"id": "tcart", "label": "t", "col": 0, "row": 4},
    {"id": "td", "label": "d", "col": 4, "row": 1},
    {"id": "tdo", "label": "o", "col": 4, "row": 2},
    {"id": "tdog", "label": "g", "col": 4, "row": 3}
  ],
  "edges": [
    {"from": "troot", "to": "tc", "label": "c"},
    {"from": "tc", "to": "tca", "label": "a"},
    {"from": "tca", "to": "tcar", "label": "r"},
    {"from": "tca", "to": "tcat", "label": "t"},
    {"from": "tcar", "to": "tcart", "label": "t"},
    {"from": "troot", "to": "td", "label": "d"},
    {"from": "td", "to": "tdo", "label": "o"},
    {"from": "tdo", "to": "tdog", "label": "g"}
  ],
  "frames": [
    {"active": ["troot"], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end"}, "caption": "search('ca'): start at the root."},
    {"active": ["tc"], "edges": [["troot", "tc"]], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end"}, "caption": "Follow 'c'."},
    {"active": ["tca"], "edges": [["tc", "tca"]], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end"}, "caption": "Follow 'a'."},
    {"active": ["tca"], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end", "tca": "not an end"}, "caption": "Path exists but the node is not a word end. search is False, starts_with is True."},
    {"active": ["troot"], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end"}, "caption": "search('cow'): start at the root."},
    {"active": ["tc"], "edges": [["troot", "tc"]], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end"}, "caption": "Follow 'c'."},
    {"active": ["tc"], "status": {"tcar": "end", "tcart": "end", "tcat": "end", "tdog": "end", "tc": "no 'o'"}, "caption": "No child 'o' under 'c'. search('cow') is False."}
  ]
}
```

Notice the difference. For "ca" the path exists but ends on a node without the end flag, so `search` is False while `starts_with` is True. For "cow" the path breaks at the missing "o", so both are False, and the walk stopped after one step.

## Prefix queries and autocomplete

The real payoff is answering questions about a whole prefix at once.

### Collecting completions

To list every word that starts with a prefix, walk to the prefix node, then run a depth-first search of its subtree and record each node with the end flag. Visiting children in sorted key order returns the words alphabetically.

```anim
{
  "type": "graph",
  "title": "Collect every word under 'ca'",
  "nodes": [
    {"id": "troot", "label": "root", "col": 2, "row": 0},
    {"id": "tc", "label": "c", "col": 1, "row": 1},
    {"id": "tca", "label": "a", "col": 1, "row": 2},
    {"id": "tcar", "label": "r", "col": 0, "row": 3},
    {"id": "tcat", "label": "t", "col": 2, "row": 3},
    {"id": "tcart", "label": "t", "col": 0, "row": 4},
    {"id": "td", "label": "d", "col": 4, "row": 1},
    {"id": "tdo", "label": "o", "col": 4, "row": 2},
    {"id": "tdog", "label": "g", "col": 4, "row": 3}
  ],
  "edges": [
    {"from": "troot", "to": "tc", "label": "c"},
    {"from": "tc", "to": "tca", "label": "a"},
    {"from": "tca", "to": "tcar", "label": "r"},
    {"from": "tca", "to": "tcat", "label": "t"},
    {"from": "tcar", "to": "tcart", "label": "t"},
    {"from": "troot", "to": "td", "label": "d"},
    {"from": "td", "to": "tdo", "label": "o"},
    {"from": "tdo", "to": "tdog", "label": "g"}
  ],
  "frames": [
    {"active": ["tca"], "edges": [["troot", "tc"], ["tc", "tca"]], "caption": "Autocomplete 'ca': walk to the prefix node first, 2 steps."},
    {"active": ["tcar"], "edges": [["tca", "tcar"]], "status": {"tcar": "found"}, "caption": "Visit 'car'. Word end: add 'car'."},
    {"active": ["tcart"], "edges": [["tcar", "tcart"]], "status": {"tcar": "found", "tcart": "found"}, "caption": "Visit 'cart'. Word end: add 'cart'."},
    {"active": ["tcat"], "edges": [["tca", "tcat"]], "status": {"tcar": "found", "tcart": "found", "tcat": "found"}, "caption": "Subtree done. Completions for 'ca': car, cart, cat. The 'd' branch was never touched."}
  ]
}
```

Notice that the "d" branch is never touched. The work is the prefix walk plus the size of the matching subtree, not the size of the whole trie.

```python
def complete(trie: Trie, prefix: str, limit: int | None = None) -> list[str]:
    node = trie._walk(prefix)
    if node is None:
        return []
    out = []
    stack = [(node, prefix)]
    while stack and (limit is None or len(out) < limit):
        node, path = stack.pop()
        if node.end:
            out.append(path)
        # push in reverse order so the smallest character is popped first
        for ch in sorted(node.children, reverse=True):
            stack.append((node.children[ch], path + ch))
    return out


assert complete(t, "ca") == ["car", "cart", "cat"]
assert complete(t, "ca", limit=2) == ["car", "cart"]
assert complete(t, "x") == []
```

Time is **O(P + S)**, where S is the number of nodes in the prefix's subtree, plus the cost of building the output strings. A `limit` stops early, which is what a search box needs: it shows 5 or 10 suggestions, not all of them. Real autocomplete systems rank by popularity rather than alphabet, usually by storing the top few completions at each node so a keystroke is answered in O(P). The case study after this lesson builds that design.

### Counting by prefix

"How many stored words start with 'ca'?" could be answered by collecting and counting, but that costs the subtree size. Instead, keep a counter on each node: every insert adds 1 to the counter of every node on its path.

```mermaid
flowchart LR
    R["root count 4"] -->|"c"| C["c count 3"]
    R -->|"d"| D["d count 1"]
    C -->|"a"| CA["ca count 3"]
    CA -->|"r"| CAR["car count 2"]
    CA -->|"t"| CAT["cat count 1"]
```

Notice that the count at "car" is 2 because both car and cart pass through it. A prefix count is now a single walk: **O(P) time**, no subtree visit. The cost is one integer per node and a slightly slower insert. The worked example below builds this.

### Wildcard search

Some problems let a query contain `.` meaning "any single character". On a normal character you follow one edge. On a `.` you must try every child. The search becomes a DFS that branches only at wildcards.

```python
def match(node: TrieNode, pattern: str, i: int = 0) -> bool:
    if i == len(pattern):
        return node.end
    ch = pattern[i]
    if ch == ".":
        return any(match(child, pattern, i + 1) for child in node.children.values())
    child = node.children.get(ch)
    return child is not None and match(child, pattern, i + 1)


assert match(t.root, "c.t") and match(t.root, "...") and match(t.root, "d.g")
assert match(t.root, "c..")          # car and cat
assert not match(t.root, "..") and not match(t.root, "c.w")
```

Without wildcards this is O(L). Each `.` can multiply the branches by the alphabet size, so the worst case is O(Σ^w × L) for w wildcards and alphabet size Σ, but in practice the trie prunes most branches fast because few prefixes exist.

The same idea solves "find every dictionary word in a grid of letters". Put the dictionary in a trie, start a DFS from each cell, and abandon a path the moment its letters stop being a prefix in the trie. Without the trie you would search the grid once per word.

### Deleting a word

Deletion is the mirror of insert, with one extra concern: leave no dead branches. First walk down to the word's last node and clear its end flag. Then, on the way back up, remove each node that now has no children and no end flag, because no stored word passes through it any more. Stop pruning at the first node that is still needed, either because it ends another word or because another branch hangs from it.

```python
def delete(trie: Trie, word: str) -> bool:
    """Remove word if present. Returns True if it was stored."""
    path = [trie.root]
    for ch in word:
        nxt = path[-1].children.get(ch)
        if nxt is None:
            return False
        path.append(nxt)
    if not path[-1].end:
        return False
    path[-1].end = False
    for i in range(len(word), 0, -1):       # prune bottom-up
        node = path[i]
        if node.end or node.children:
            break
        del path[i - 1].children[word[i - 1]]
    return True


assert delete(t, "cart") and not t.search("cart") and t.search("car")
assert "t" not in t._walk("car").children     # the dead "t" node is gone
assert not delete(t, "ca")                    # a prefix, not a word
t.insert("cart")                              # restore for later examples
```

Deletion is **O(L) time** and O(L) extra space for the path. Deleting "cart" removes one node. Deleting "car" while "cart" is still stored only clears a flag, because the "car" node still has a child.

## Memory, and when not to use a trie

Tries trade memory for prefix speed, and in Python the trade is steep. Measured on CPython 3.11 (64-bit) with `sys.getsizeof`, a node object with `__slots__` is 48 bytes and its children dict is 64 bytes empty or 184 bytes with one entry. So a node costs roughly 230 bytes before counting any characters. A 6-letter word with no shared prefix adds 6 nodes, about 1,400 bytes, while the same word stored as a Python string is about 55 bytes. Your numbers will differ by version and platform, but the order of magnitude holds.

Shared prefixes are what recover the cost. A dictionary of English words shares a lot near the root; random IDs share almost nothing.

```mermaid
flowchart TD
    Q{"What do you ask?"} -->|"Is x in the set?"| H["Hash set: O(L) to hash, low memory"]
    Q -->|"Words with prefix p?"| T["Trie: O(P + matches)"]
    Q -->|"Range of keys in sorted order?"| S["Sorted list + bisect"]
    T --> M{"Memory tight?"}
    M -->|"yes"| R["Compressed trie or sorted list"]
```

Notice the sorted list. With all words in a sorted Python list, `bisect_left(words, "ca")` finds the first word that could start with "ca" in O(L log n) time, and the matches follow it contiguously. For a set that rarely changes, that is often the simplest and most memory-efficient way to do prefix lookups. A trie wins when the set changes often, when you need per-prefix counters or top-k caches, or when you walk character by character, as in the grid search.

Two common variations reduce memory:

- **Array children.** For a fixed lowercase alphabet, a list of 26 slots per node makes each step a direct index. It is fast but wastes space when most slots are empty.
- **Compressed tries** (also called radix trees or Patricia tries) merge chains of single-child nodes into one edge labelled with a whole substring. The trie of "cart" and "carton" then needs a node for "car", one edge "t" and one edge "on", instead of six nodes.

## Worked example

**Problem.** A support tool stores ticket tags and needs two queries: how many stored tags start with a given prefix, and are any two stored tags such that one is a prefix of the other? The tags are: "bill", "billing", "bug", "build", "buy".

**Step 1: choose the node fields.** Each node gets `children`, `end` and `count`, where `count` is how many stored words pass through the node.

**Step 2: insert and count.** Each insert walks its characters and adds 1 to every node it enters.

```python
class CountingTrie:
    def __init__(self):
        self.root = {"children": {}, "end": False, "count": 0}

    def insert(self, word: str) -> None:
        node = self.root
        node["count"] += 1
        for ch in word:
            node = node["children"].setdefault(ch, {"children": {}, "end": False, "count": 0})
            node["count"] += 1
        node["end"] = True

    def count_prefix(self, prefix: str) -> int:
        node = self.root
        for ch in prefix:
            node = node["children"].get(ch)
            if node is None:
                return 0
        return node["count"]

    def has_prefix_pair(self) -> bool:
        """True if some stored word is a prefix of another stored word."""
        stack = [self.root]
        while stack:
            node = stack.pop()
            if node["end"] and node["children"]:
                return True
            stack.extend(node["children"].values())
        return False


tags = CountingTrie()
for w in ["bill", "billing", "bug", "build", "buy"]:
    tags.insert(w)
assert tags.count_prefix("b") == 5
assert tags.count_prefix("bu") == 3
assert tags.count_prefix("bil") == 2
assert tags.count_prefix("x") == 0
assert tags.has_prefix_pair()          # "bill" is a prefix of "billing"
```

**Step 3: read the counts.** After the five inserts:

| Prefix | Words through it | count |
|---|---|---|
| b | bill, billing, bug, build, buy | 5 |
| bi | bill, billing | 2 |
| bill | bill, billing | 2 |
| bu | bug, build, buy | 3 |
| bui | build | 1 |

**Step 4: the prefix-pair question.** A word is a prefix of another exactly when its end node also has children. The "bill" node has `end = True` and a child "i", so the answer is yes. That check visits each node once.

**Step 5: cost.** Inserting all tags costs O(total characters): 4 + 7 + 3 + 5 + 3 = 22 character steps, creating 13 nodes besides the root, because the shared prefixes "b", "bi", "bil", "bill" and "bu" are stored once. Each `count_prefix` call is O(P). The prefix-pair check is O(number of nodes). Sorting the tags and comparing neighbours would also solve the pair question, in O(n log n × L) time, but the trie answers the count query with no extra work.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Hash set | O(L) lookups, compact, simple | No prefix queries | Only exact membership |
| Trie with dict children | O(P) prefix walk, any alphabet, cheap updates | Hundreds of bytes per node in Python | Prefix counts, autocomplete, character-by-character search |
| Trie with array children | One index per step | Σ slots per node, mostly empty | Small fixed alphabet and speed matters |
| Compressed trie | Far fewer nodes on sparse data | Edge splitting makes inserts trickier | Large sets of long keys with few shared branches |
| Sorted list + bisect | Minimal memory; O(L log n) to find a prefix range | O(n) insert | Mostly static word lists |

Failure modes:

- **Memory blow-up on unshared keys.** Long random strings, such as UUIDs, share almost no prefixes, so the trie has a node per character. A hash set is far smaller.
- **Unbounded completion lists.** Collecting every word under "a" in a large dictionary returns tens of thousands of results. Always cap the output.
- **Deleting without cleanup.** Clearing an end flag leaves dead branches that still consume memory and confuse `starts_with`. Remove nodes that have no children and no end flag on the way back up, or keep counts and treat count 0 as absent.

## Common mistakes

- **Treating a path as a word:** `search("ca")` must check the end flag, not just that the path exists. Keep `search` and `starts_with` as separate methods.
- **Building strings on every step of a deep DFS:** `path + ch` copies the string each time. For long words, keep a list of characters and join only when you emit a word.
- **Using a trie for exact lookups only:** it costs far more memory than a set and is not faster. Use a set unless you need prefixes.
- **Forgetting the counter on the root or the last node:** prefix counts come out one short for the empty prefix or the whole word. Increment on every node you enter, including the final one.
- **Wildcard search without pruning:** trying all 26 letters at every position instead of only existing children explodes the search. Iterate over `node.children`, not over the alphabet.

## In an interview

Tries appear in "implement a prefix tree", "add and search words with wildcards", "word search in a grid with many words", "replace words with their shortest root", "longest word built one letter at a time", and in design questions about autocomplete.

A strong answer explains why a hash set cannot answer prefix questions, gives O(L) per operation independent of n, mentions the memory cost per node, and names the right node fields for the question (end flag, count, or cached top-k).

Likely follow-ups:

- **"How would you rank suggestions by popularity?"** Store a frequency on each end node and cache the top k completions at each node, updated on insert. A keystroke then costs O(P) plus reading k items.
- **"How do you delete a word?"** Walk to it, clear the end flag, and on the way back up remove any node that now has no children and no end flag. With counters, decrement along the path.
- **"What if the word list does not fit in memory?"** Use a compressed trie, or shard by first character, or switch to a sorted list on disk where a prefix becomes a contiguous range.

## Practice

1. Given a dictionary of root words and a sentence, replace each word in the sentence by the shortest root that is its prefix, if one exists. For roots ["cat", "ca", "bat"], the word "cattle" becomes "ca". Describe the approach and cost.

> [!TIP]
> **Answer:** Insert all roots into a trie. For each sentence word, walk the trie character by character and stop at the first node with the end flag: that is the shortest root. If the path breaks first, keep the word. Building is O(total root characters) and each word costs O(min(L, longest root)).

2. Find the longest common prefix of a list of strings using a trie. When does the walk stop?

> [!TIP]
> **Answer:** Insert all strings, then walk from the root while the current node has exactly one child and is not a word end. Stop at a branch or at the end of the shortest string. Time is O(total characters). A direct scan comparing characters across strings has the same bound with less memory, so mention both.

3. Your trie stores 2 million random 32-character hexadecimal IDs. Estimate the node count and say whether a trie is a good choice.

> [!TIP]
> **Answer:** Random IDs share only very short prefixes: with 16 symbols, the first 5 or so levels fill up (16⁵ ≈ 1 million) and below that almost every ID has its own branch. So the trie has close to 2 million × 27 ≈ 54 million nodes. At roughly 230 bytes per node in CPython that is over 10 GB. A hash set of the IDs is a far better choice unless you need prefix queries.

## Recap

- A trie stores strings as paths of characters; shared prefixes are stored once.
- Insert, search and prefix checks cost O(L), independent of the number of words.
- The end flag separates a stored word from a prefix that merely exists.
- Autocomplete walks to the prefix node, then runs a capped DFS of its subtree.
- Counters on nodes answer "how many words start with p" in O(P).
- Wildcards turn the search into a DFS that branches only at `.`.
- Tries cost hundreds of bytes per node in Python; use a hash set for exact lookups and a sorted list for static prefix lookups.

## Further reading

- [Fredkin, Trie Memory (CACM, 1960)](https://doi.org/10.1145/367390.367400): the paper that introduced the trie for storing and retrieving keys by their characters.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): includes radix trees as an end-of-chapter problem in the binary search trees chapter, and background on hashing for comparison.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on hashing and set interfaces, the baseline a trie competes with.
- [Python docs: sys.getsizeof](https://docs.python.org/3/library/sys.html#sys.getsizeof): how to measure the per-object memory figures used in this lesson.
