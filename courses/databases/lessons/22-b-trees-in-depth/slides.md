---
title: "B-trees in depth"
subtitle: "Module 5: Storage engines and internals"
---

<!-- layout: title -->
# B-trees in depth
Why a billion keys need only four levels.

???
This lesson opens up the index structure almost every relational database uses. We compute its height, watch a node split, and count what each write really costs.

---

<!-- layout: numbers -->
# One lookup, two trees
- **500 M** keys in the index
- **29 levels** in a binary search tree
- **4 levels** in a B-tree with 8 KB nodes
- **28 MB** keeps the top three levels cached

???
A binary tree compares one key per node, so a cold lookup could touch twenty-nine pages. A B-tree node is a whole page holding hundreds of keys. Its upper levels are so small they stay in memory, so a lookup costs about one disk read.

---

<!-- layout: diagram -->
# Nodes are pages
```mermaid
flowchart TD
    R["Root: 1000 | 2000"] --> I1["Internal: below 1000"]
    R --> I2["Internal: 1000 to 1999"]
    I2 --> L1["Leaf: 1000 to 1004"]
    I2 --> L2["Leaf: 1005 to 1010"]
    L1 --> L2
```
Separators route the search; leaves hold entries and link sideways.

???
Internal nodes hold sorted separator keys and child pointers. Every leaf sits at the same depth, and leaves link to their neighbours so range scans walk along the bottom. This is the B plus tree shape databases use.

---

<!-- layout: section -->
# Height arithmetic
Fan-out does all the work.

???
Let us put numbers on why the tree stays shallow. The answer depends almost entirely on how many entries fit in one page.

---

<!-- layout: code -->
# The formula
```text
entry  ≈ 8 B header + 8 B bigint + 4 B slot = 20 B
fan-out f ≈ 8,100 / 20 ≈ 400
leaf L ≈ 360 entries at fillfactor 90

capacity(h) = L × f^(h − 1)
height(N)   = 1 + ceil(log_f(N / L))
```

???
In PostgreSQL a bigint entry costs about twenty bytes, so a page holds about four hundred. Leaves are built ninety percent full by default. Each extra level multiplies capacity by the fan-out.

---

<!-- layout: anim -->
# Capacity grows by 400 per level

```anim
{
  "type": "table",
  "title": "Capacity by height, fan-out 400",
  "columns": ["Height", "Leaf pages", "Keys"],
  "frames": [
    { "rows": [["1", "1", "360"]], "caption": "One page holds 360 keys." },
    { "rows": [["1", "1", "360"], ["2", "400", "144,000"]], "caption": "Two levels hold 144,000 keys." },
    { "rows": [["1", "1", "360"], ["2", "400", "144,000"], ["3", "160,000", "57.6 M"]], "caption": "Three levels hold 57.6 million." },
    { "rows": [["1", "1", "360"], ["2", "400", "144,000"], ["3", "160,000", "57.6 M"], ["4", "64 M", "23 B"]], "highlightRows": [3], "caption": "Four levels hold 23 billion." }
  ]
}
```

???
A single page is a tree of height one. A root with four hundred children holds a hundred and forty-four thousand keys. Three levels reach fifty-seven million, and four reach twenty-three billion. Most real indexes are three or four levels deep.

---

<!-- layout: section -->
# Splits
What happens when a page is full.

???
Inserts are easy until a leaf runs out of room. Then the tree has to reorganise, and that is where its shape guarantees come from.

---

<!-- layout: anim -->
# Inserting 33 into a full leaf

```anim
{
  "type": "graph",
  "title": "Leaf split, max 3 keys per leaf",
  "nodes": [
    { "id": "r", "label": "Root", "col": 2, "row": 0 },
    { "id": "a", "label": "Leaf A", "col": 0, "row": 2 },
    { "id": "b", "label": "Leaf B", "col": 2, "row": 2 },
    { "id": "c", "label": "Leaf C (new)", "col": 3, "row": 2 },
    { "id": "d", "label": "Leaf D", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "r", "to": "a" },
    { "from": "r", "to": "b" },
    { "from": "r", "to": "c" },
    { "from": "r", "to": "d" }
  ],
  "frames": [
    { "active": ["r", "a", "b", "d"], "muted": ["c"], "status": { "r": "20 | 40", "a": "5 10", "b": "20 30 35", "d": "40 50" }, "caption": "Leaf B is full." },
    { "active": ["r", "b"], "edges": [["r", "b"]], "muted": ["c"], "status": { "r": "20 | 40", "a": "5 10", "b": "20 30 33 35", "d": "40 50" }, "caption": "33 routes to B, which overflows." },
    { "active": ["b", "c"], "status": { "r": "20 | 40", "a": "5 10", "b": "20 30", "c": "33 35", "d": "40 50" }, "caption": "The upper half moves to new leaf C." },
    { "active": ["r", "c"], "edges": [["r", "c"]], "status": { "r": "20 | 33 | 40", "a": "5 10", "b": "20 30", "c": "33 35", "d": "40 50" }, "caption": "Separator 33 goes up to the root." }
  ]
}
```

???
Key thirty-three belongs in leaf B, which is already full. The engine allocates leaf C and moves the upper half there. Then it adds separator thirty-three to the root. Three pages changed for one insert.

---

<!-- layout: bullets -->
# Why all leaves stay at the same depth
- A split adds a **sibling**, never a child
- A full parent splits too, **recursively upwards**
- Only a **root split** adds a level
- So the tree grows from the top, evenly

???
Splits only ever create siblings at the same level. When the root itself splits, a new root is created above it, so every path gets one level longer at the same time. That is why every lookup costs the same number of steps.

---

<!-- layout: compare -->
# Random versus increasing keys
## Random UUIDs
- Inserts land on **any leaf**
- Leaves settle near **69% full**
- Whole index must be cached
## Sequence or UUIDv7
- Inserts hit the **rightmost leaf**
- PostgreSQL fills left pages to **fillfactor**
- Hot path is a few pages

???
Random keys split leaves all over the tree and leave them about two thirds full on average. Increasing keys always append on the right, and the engine fills pages densely behind them. Once an index is bigger than memory, random keys also mean a random read for every insert.

---

<!-- layout: diagram -->
# Lehman and Yao: right links
```mermaid
sequenceDiagram
    participant W as Writer
    participant B as Leaf B
    participant R as Reader
    W->>B: split, set high key 33, link to C
    R->>B: search 35
    B-->>R: above high key, follow right link
```
Readers recover from a split without locking the parent.

???
A B-link tree gives each node a high key and a pointer to its right sibling. A reader that lands on a page just after a split notices its key is above the high key and follows the link. PostgreSQL's B-tree is based on this design.

---

<!-- layout: statement -->
# A 20-byte insert can write 16 KB
The leaf page, plus a full-page image in the WAL after a checkpoint.

???
B-trees update pages in place, so the unit of writing is a whole page. In PostgreSQL the first change to a page after a checkpoint also logs a full copy of it. That is write amplification of several hundred times before any split.

---

<!-- layout: anim -->
# Where the bytes go

```anim
{
  "type": "bars",
  "title": "Bytes written for one entry (illustrative)",
  "unit": "KB",
  "frames": [
    { "bars": [{ "label": "Logical change", "value": 0.02 }], "caption": "One 20-byte entry." },
    { "bars": [{ "label": "Logical change", "value": 0.02 }, { "label": "Leaf page", "value": 8 }, { "label": "Full-page image", "value": 8 }], "caption": "Page write plus WAL page image: 16 KB." },
    { "bars": [{ "label": "Logical change", "value": 0.02 }, { "label": "Leaf page", "value": 8 }, { "label": "Full-page image", "value": 8 }, { "label": "Split: 2 more", "value": 16 }], "highlight": ["Split: 2 more"], "caption": "A split adds two more pages." }
  ]
}
```

???
The logical change is too small to see. The page write and the full-page image dominate, and a split adds the new leaf and the parent. Many changes to the same page between checkpoints share these costs, which is why sequential inserts amplify less.

---

<!-- layout: bullets -->
# Deletes and merges
- PostgreSQL **does not merge** half-empty leaves
- `VACUUM` can remove leaves that are **completely empty**
- InnoDB merges below **MERGE_THRESHOLD**, 50% by default
- Plan a rebuild after large range deletes

???
Textbook B-trees rebalance on delete. Real engines are lazier because merging costs writes. After purging a large key range, expect the index to stay larger than necessary until you rebuild it.

---

<!-- layout: quiz -->
# Fan-out 300, 300 keys per leaf. Largest key count at height 3?
- 90,000
- 900
- 27 million (correct)
- 8.1 billion

???
Capacity is leaf size times fan-out to the power of height minus one. Three hundred times three hundred squared is twenty-seven million. Eight point one billion would need height four.

---

<!-- layout: recap -->
# Recap
- Nodes are pages: fan-out in the **hundreds**, height **3 or 4**
- Upper levels stay cached: about **one read** per lookup
- Full nodes **split**; only root splits add height
- B+ trees keep entries in **linked leaves**; B-link trees add right links
- In-place page writes cause **write amplification**

???
B-trees are shallow, predictable and good at reads and ranges. Their weakness is writes, especially random ones. Next lesson we look at LSM trees, which trade some read cost for much cheaper writes.
