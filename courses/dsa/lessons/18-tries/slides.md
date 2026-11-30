---
title: "Tries"
subtitle: "Module 4: Trees"
---

<!-- layout: title -->
# Tries
Prefix trees: find every word that starts with what the user typed.

???
This lesson is about tries, the structure behind autocomplete and many word puzzles. We will build one, query it by prefix, and be honest about what it costs in memory.

---

<!-- layout: numbers -->
# Autocomplete by brute force
- **500,000** product names
- **500,000** prefix checks per keystroke
- **5 million** checks for one 10-letter query
- **2 steps** to reach "ca" in a trie

???
Checking every name on every keystroke does not scale. A hash set cannot help, because hashing scatters similar strings. A trie reaches the region for a prefix in one step per typed character, however many names there are.

---

<!-- layout: diagram -->
# Shared prefixes, stored once
```mermaid
flowchart TD
    R["root"] -->|"c"| C["c"]
    R -->|"d"| D["d"]
    C -->|"a"| CA["ca"]
    CA -->|"r"| CAR["car (end)"]
    CA -->|"t"| CAT["cat (end)"]
    D -->|"o"| DO["do"]
    DO -->|"g"| DOG["dog (end)"]
```
A path spells a prefix. An end flag marks a stored word.

???
Each edge is one character. Car and cat share the path for c-a. The node for c-a exists, but it has no end flag, so "ca" is a prefix and not a stored word. That flag is the difference between search and starts-with.

---

<!-- layout: code -->
# Insert is one walk
```python
class TrieNode:
    __slots__ = ("children", "end")
    def __init__(self):
        self.children, self.end = {}, False

def insert(root, word):
    node = root
    for ch in word:
        node = node.children.setdefault(ch, TrieNode())
    node.end = True
```

???
Walk the characters. Where a child is missing, create it. At the end, set the flag. That is O of L for a word of length L, and it does not depend on how many words the trie already holds.

---

<!-- layout: anim -->
# Insert "cart"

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

Only the last character needs a new node.

???
The trie already holds car, cat and dog. Inserting cart follows c, a and r, which all exist. Only the t under car is new. Then we set the end flag. Words with long shared prefixes are almost free to add.

---

<!-- layout: anim -->
# Two ways a search fails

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

A path that exists is not always a word.

???
Searching for c-a follows two edges and lands on a node without the end flag, so search says false but starts-with says true. Searching for c-o-w breaks at the missing o after one step, so both say false.

---

<!-- layout: compare -->
# search vs starts_with
## search(word)
- Walk every character
- Path must exist
- Last node must have the end flag
## starts_with(prefix)
- Walk every character
- Path must exist
- Flag does not matter

???
Both are the same walk, O of L. The only difference is the final check. Mixing them up is the most common trie bug in interviews.

---

<!-- layout: section -->
# Prefix queries
Answer questions about every word under a prefix.

???
The real payoff of a trie is answering questions about a whole group of words at once: list them, count them, or match a pattern. Each one starts with the same short walk to the prefix node.

---

<!-- layout: anim -->
# Collect completions for "ca"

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

Walk to the prefix, then DFS its subtree only.

???
First walk two steps to the c-a node. Then a depth-first search of that subtree visits car, cart and cat and records each word end. The d branch is never touched. Cap the results, because a search box shows only a handful.

---

<!-- layout: diagram -->
# Counts answer "how many?" in O(P)
```mermaid
flowchart LR
    R["root: 4"] -->|"c"| C["c: 3"]
    R -->|"d"| D["d: 1"]
    C -->|"a"| CA["ca: 3"]
    CA -->|"r"| CAR["car: 2"]
    CA -->|"t"| CAT["cat: 1"]
```
Each insert adds 1 to every node on its path.

???
Store a counter on each node and bump it on every insert that passes through. Then the number of words with a prefix is just the counter at the end of the prefix walk. No subtree visit needed.

---

<!-- layout: bullets -->
# Wildcards and grids
- `.` means any one character: try every existing child
- Normal characters still follow one edge
- Grid word search: DFS cells, stop when not a prefix
- Iterate `node.children`, never the whole alphabet

???
A wildcard turns the search into a depth-first search that branches only at the dot. For finding many dictionary words in a letter grid, put the words in a trie and abandon any path the moment it stops being a prefix. That pruning is what makes it fast.

---

<!-- layout: numbers -->
# The memory bill in CPython 3.11
- **48 bytes** per node object with `__slots__`
- **184 bytes** for a children dict with one entry
- **About 230 bytes** per node in total
- **About 55 bytes** for a 6-letter string

???
These are measurements with sys dot getsizeof on a sixty-four bit build, and they vary by version. The point is the ratio: a trie can use twenty times the memory of plain strings when keys share few prefixes.

---

<!-- layout: compare -->
# Trie or something else?
## Use a trie
- Prefix counts and completions
- Frequent inserts and deletes
- Character-by-character search
## Use something else
- Exact membership: hash set
- Static list: sorted list and bisect
- Random IDs: almost no shared prefixes

???
A trie earns its memory only when you ask prefix questions. For exact lookups a hash set is smaller and just as fast. For a word list that rarely changes, a sorted list with binary search finds the prefix range with far less memory.

---

<!-- layout: quiz -->
# The trie holds "cart" only. What does search("car") return?
- True, because the path c-a-r exists
- False, because the "car" node has no end flag (correct)
- An error, because "car" is shorter than "cart"
- True, because starts_with("car") is True

???
The path exists because cart passes through it, but no word ends at the r node. So search returns false while starts-with returns true. Always check the flag.

---

<!-- layout: recap -->
# Recap
- Paths spell prefixes; end flags mark words
- Insert, search and prefix checks are O(L)
- Completions: walk to the prefix, then capped DFS
- Node counters give prefix counts in O(P)
- Pay attention to memory: hundreds of bytes per node

???
A trie trades memory for prefix speed. Use it when the question is about prefixes, keep search and starts-with separate, cap your outputs, and pick a hash set when you only need membership. Next, segment trees and Fenwick trees answer range questions on arrays.
