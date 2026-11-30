---
title: "B-trees in depth"
slug: "22-b-trees-in-depth"
number: 22
module: "internals"
summary: "Node layout, fan-out and height arithmetic, splits and merges, B+ trees, concurrent access and B-tree write amplification."
objectives:
  - "Compute B-tree height from fan-out"
  - "Walk through inserts with node splits"
  - "Explain B-tree write amplification"
prerequisites: ["11-how-indexes-work", "21-pages-buffers-and-storage-layout"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Comer, The Ubiquitous B-Tree (ACM Computing Surveys, 1979)"
    url: "https://doi.org/10.1145/356770.356776"
  - title: "Lehman and Yao, Efficient Locking for Concurrent Operations on B-Trees (ACM TODS, 1981)"
    url: "https://doi.org/10.1145/319628.319663"
  - title: "PostgreSQL documentation: B-Tree Indexes"
    url: "https://www.postgresql.org/docs/current/btree.html"
  - title: "PostgreSQL source: nbtree README"
    url: "https://github.com/postgres/postgres/blob/master/src/backend/access/nbtree/README"
  - title: "MySQL Reference Manual: Configuring the Merge Threshold for Index Pages"
    url: "https://dev.mysql.com/doc/refman/8.0/en/index-page-merge-threshold.html"
---

## Why this matters

A table has 500 million rows and a `bigint` primary key. Your service looks rows up by key 20,000 times a second. How many disk reads does one lookup need?

If the keys were in a balanced binary search tree, each node would hold one key and the tree would be about log₂(500,000,000) ≈ 29 levels deep. Each level is a pointer to somewhere else on disk, so a cold lookup could need up to 29 random reads. On an SSD at 0.1 ms per read (illustrative), that is about 3 ms per lookup, and 20,000 lookups a second would need 580,000 random reads a second.

A B-tree on the same keys, with 8 KB nodes, is 4 levels deep. The top three levels fit in about 28 MB of memory, so they stay cached and a lookup costs one leaf read. That is the whole point of the B-tree: it matches the tree's node size to the page size, so each disk read buys hundreds of comparisons instead of one.

Comer called it "ubiquitous" in 1979, and that is still true. Almost every relational database uses a B-tree variant as its default index. This lesson takes it apart: what is in a node, why the tree stays shallow, what happens when a node fills up, and what all of that costs on writes.

## Mental model

Picture a dictionary with a thumb index. The tabs on the edge send you to the right letter. A header on each page tells you the first and last word on it. You never read more than a couple of tabs and one page to find any word.

A B-tree is the same idea, stacked. Each node is one page. An internal node holds sorted **separator keys** and pointers to children; each pointer covers the range between two separators. Leaf nodes hold the actual index entries.

```mermaid
flowchart TD
    R["Root: 1000 | 2000"] --> I1["Internal: keys below 1000"]
    R --> I2["Internal: 1000 to 1999"]
    R --> I3["Internal: 2000 and up"]
    I2 --> L1["Leaf: 1000 to 1004"]
    I2 --> L2["Leaf: 1005 to 1010"]
    I2 --> L3["Leaf: ..."]
    L1 --> L2
    L2 --> L3
```

Notice three things. Every leaf is at the same depth, so every lookup costs the same number of steps. Each node has many children, not two. And the leaves are linked to their neighbours, so a range scan walks sideways along the bottom without going back up.

## Node layout, fan-out and height

### What is in a node

A B-tree node is a slotted page (lesson 21) whose entries are kept in key order. In PostgreSQL's B-tree, a leaf entry for a `bigint` key is roughly:

- an 8-byte index tuple header, which includes the 6-byte heap tuple identifier (page, slot);
- the 8-byte key;
- a 4-byte line pointer in the page's slot array.

That is about 20 bytes per entry. An 8 KB page, after its header and the B-tree's special space, has a little over 8,100 usable bytes, so it holds roughly 400 entries. Internal entries are similar in size: a separator key plus a child page number.

The number of children per internal node is the **fan-out**. With roughly 400 entries per internal page, the fan-out is about 400. Wider keys reduce it: a 36-byte text UUID or a long composite key can cut fan-out to 100 or 150.

PostgreSQL also leaves free room in leaves when it builds an index. The default `fillfactor` for B-tree indexes is 90, so a freshly built leaf holds about 360 entries, leaving space for later inserts without immediate splits.

### Height arithmetic

Let *f* be the fan-out of internal nodes and *L* the number of entries per leaf. A tree of height *h* (counting the leaf level) has at most *f*^(h−1) leaves, so it can hold:

```text
capacity(h) = L × f^(h − 1)
height(N)   = 1 + ceil(log_f(N / L))
```

With *L* = 360 and *f* = 400:

| Height | Leaf pages (max) | Keys (approx) |
|---|---|---|
| 1 | 1 | 360 |
| 2 | 400 | 144,000 |
| 3 | 160,000 | 57.6 million |
| 4 | 64 million | 23 billion |

Notice how quickly it grows. Each level multiplies capacity by 400. Most tables you will ever index fit in a B-tree of height 3 or 4.

```anim
{
  "type": "table",
  "title": "Capacity by height, fan-out 400, 360 keys per leaf",
  "columns": ["Height", "Leaf pages", "Keys", "Example"],
  "frames": [
    { "rows": [["1", "1", "360", "a lookup table"]], "highlight": [[0, 2]], "caption": "A single page holds 360 keys; the root is the leaf." },
    { "rows": [["1", "1", "360", "a lookup table"], ["2", "400", "144,000", "a small app"]], "highlight": [[1, 2]], "caption": "One root with 400 children holds 144,000 keys." },
    { "rows": [["1", "1", "360", "a lookup table"], ["2", "400", "144,000", "a small app"], ["3", "160,000", "57.6 M", "a busy service"]], "highlight": [[2, 2]], "caption": "Three levels reach 57.6 million keys." },
    { "rows": [["1", "1", "360", "a lookup table"], ["2", "400", "144,000", "a small app"], ["3", "160,000", "57.6 M", "a busy service"], ["4", "64 M", "23 B", "very large tables"]], "highlightRows": [3], "caption": "Four levels reach 23 billion keys; height grows with the log of N." }
  ]
}
```

Notice that the jump from 3 to 4 levels covers everything from about 58 million to 23 billion keys. Adding a level is rare, and it only ever adds one read per lookup.

### Why the top stays in memory

The upper levels are tiny compared with the leaves. For a height-4 tree with 1.4 million leaves, the level above has about 3,500 pages, the next about 9, and the root 1. That is about 3,500 pages, 28 MB at 8 KB each, against more than 11 GB of leaves. Every lookup touches the root and the internal levels, so clock sweep or LRU keeps them hot. In practice a lookup costs one leaf read on a miss, plus the table row if the index does not cover the query.

## Inserts, splits and merges

### Insert into a leaf

To insert a key, search from the root to the leaf whose range contains it, then add the entry in sorted position. If the leaf has room, that is the whole job: one page changes.

### Splitting a full leaf

If the leaf is full, the engine **splits** it:

1. Allocate a new page.
2. Move roughly the upper half of the entries to the new page.
3. Insert a separator for the new page into the parent: the smallest key of the new page, or a shorter key that still divides the two halves.
4. If the parent is full too, split the parent the same way, and so on upwards.
5. If the root splits, create a new root with two children. The tree is now one level taller.

```anim
{
  "type": "graph",
  "title": "Inserting 33 splits a full leaf (max 3 keys per leaf)",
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
    { "active": ["r", "a", "b", "d"], "muted": ["c"], "status": { "r": "20 | 40", "a": "5 10", "b": "20 30 35", "d": "40 50" }, "caption": "The root routes by separators 20 and 40; leaf B is full." },
    { "active": ["r", "b"], "edges": [["r", "b"]], "muted": ["c"], "status": { "r": "20 | 40", "a": "5 10", "b": "20 30 33 35", "d": "40 50" }, "caption": "Key 33 belongs between 20 and 40, so it goes to leaf B, which overflows." },
    { "active": ["b", "c"], "status": { "r": "20 | 40", "a": "5 10", "b": "20 30", "c": "33 35", "d": "40 50" }, "caption": "A new page C takes the upper half: B keeps 20 30, C gets 33 35." },
    { "active": ["r", "c"], "edges": [["r", "c"]], "status": { "r": "20 | 33 | 40", "a": "5 10", "b": "20 30", "c": "33 35", "d": "40 50" }, "caption": "Separator 33 is added to the root, which now points at four leaves." },
    { "active": ["r", "a", "b", "c", "d"], "status": { "r": "20 | 33 | 40", "a": "5 10", "b": "20 30", "c": "33 35", "d": "40 50" }, "caption": "All leaves are still at the same depth; the tree grew wider, not taller." }
  ]
}
```

Notice that one insert changed three pages: the old leaf, the new leaf and the parent. If the root had been full, it would have split too, and a new root would have been created above it. That is the only way a B-tree grows taller, which is why every leaf always stays at the same depth.

```mermaid
flowchart TD
    I["Insert key"] --> F{"Leaf has room?"}
    F -->|"yes"| W["Write 1 page"]
    F -->|"no"| S["Split leaf: 2 pages"]
    S --> P{"Parent has room?"}
    P -->|"yes"| W2["Add separator: 3 pages total"]
    P -->|"no"| SP["Split parent, repeat upwards"]
    SP --> RT["Root split: new root, height + 1"]
```

### How full do pages stay?

A split leaves two half-full pages. Where later inserts land decides what happens next.

- **Random keys** (for example random UUIDs) land all over the tree. Each leaf fills, splits into two halves, and the halves fill again. A classic analysis by Yao shows that under random inserts, leaves end up about 69% full on average (ln 2). So the index is about 1.4 times larger than a fully packed one.
- **Increasing keys** (a sequence or a timestamp) always land in the rightmost leaf. A 50/50 split would leave a trail of half-empty pages that never receive another key. Engines detect this. PostgreSQL, when splitting the rightmost leaf, leaves the left page filled up to the fillfactor and puts the rest on the new page, so pages behind the insertion point stay about 90% full.

Increasing keys also keep the "hot" part of the index, the rightmost leaf and its parents, in a handful of cached pages. Random keys need the whole index cached to avoid a disk read per insert. This is one concrete reason to prefer sequential or time-ordered keys (such as UUIDv7) over fully random ones for large tables.

### Deletes and merges

Deleting a key removes an entry from a leaf. In theory a B-tree merges or rebalances a node when it falls below half full, so all nodes stay at least half full. Real engines are lazier, because merging costs writes and the space is often refilled soon:

- **PostgreSQL** does not merge half-empty leaves. Dead entries are removed, and a leaf that becomes completely empty can be deleted from the tree by `VACUUM`. Space in partly empty pages is reused only by keys that fall in the same range.
- **InnoDB** tries to merge an index page with a neighbour when its fill drops below a configurable `MERGE_THRESHOLD`, 50% by default.

The result: after a large delete of a key range, an index can stay bigger than needed until it is rebuilt (`REINDEX` in PostgreSQL, `OPTIMIZE TABLE` in MySQL).

## B+ trees and concurrent access

### B-tree versus B+ tree

In the original B-tree described by Bayer and McCreight, internal nodes hold full entries, so a search can stop early at an internal node. Comer's survey describes the **B+ tree** variant, which almost every database uses:

| Feature | B-tree | B+ tree |
|---|---|---|
| Where entries live | Every node | Leaves only |
| Internal nodes hold | Keys and their data | Separator keys and child pointers |
| Fan-out | Lower, data takes room | Higher, separators are small |
| Range scan | In-order tree walk, up and down | Follow linked leaves sideways |
| Lookup cost | Varies, may stop early | Always the same depth |

Because internal nodes hold only separators, they can be short. A separator only has to divide two neighbouring leaves, so if one leaf ends with `"Smith, Alexandra"` and the next starts with `"Smyth, Ben"`, the separator `"Smy"` is enough. This **suffix truncation** raises fan-out further. PostgreSQL has truncated separator keys since version 12.

When people say "B-tree index" in a database, they almost always mean a B+ tree.

### Concurrency: the Lehman and Yao B-link tree

A split changes several pages. What if another session is reading the tree at the same moment? A naive approach locks every node on the path from the root down, which blocks everyone at the root.

Lehman and Yao (1981) proposed the **B-link tree**. Each node gets two extra fields:

- a **right link**, pointing to its right sibling at the same level;
- a **high key**, the upper bound of keys that belong in this node.

A split first creates the new right page and links it, and only then adds the separator to the parent. A reader that arrives at the old page in between sees that the key it wants is above the page's high key and simply follows the right link. It never needs a lock on the parent to stay correct. Writers lock only a small, constant number of nodes at a time.

```mermaid
sequenceDiagram
    participant W as Writer
    participant B as Leaf B
    participant C as New leaf C
    participant R as Reader
    W->>C: write upper half, link B to C
    W->>B: set high key 33
    R->>B: search for 35
    B-->>R: 35 above high key, follow right link
    R->>C: found 35
    W->>W: then add separator 33 to parent
```

Notice that the reader finds 35 even though the parent does not yet know about leaf C. The right link covers the gap. PostgreSQL's B-tree implementation, according to its source README, is based on Lehman and Yao's algorithm with some changes.

## Write amplification

**Write amplification** is the ratio of bytes the storage device writes to bytes the application logically changed. B-trees update pages in place, so their unit of writing is a whole page, however small the change.

Take one insert of a 20-byte index entry into a random leaf:

- The leaf page (8 KB) becomes dirty and will eventually be written back.
- The WAL records the change. In PostgreSQL, if this is the first change to the page since the last checkpoint, and `full_page_writes` is on (the default), the WAL record includes a full copy of the page, another 8 KB, to protect against torn writes.
- If the leaf splits, three pages are written instead of one.

So one 20-byte entry can cost about 16 KB of writes, an amplification of roughly 800. The real ratio is usually lower, because many changes to the same page between checkpoints share one page write and one full-page image. Sequential inserts get the most sharing; random inserts into an index much larger than memory get the least.

```anim
{
  "type": "bars",
  "title": "Bytes written for one 20-byte index entry (illustrative)",
  "unit": "KB",
  "frames": [
    { "bars": [{ "label": "Logical change", "value": 0.02 }], "caption": "The application adds one 20-byte entry." },
    { "bars": [{ "label": "Logical change", "value": 0.02 }, { "label": "Leaf page", "value": 8 }], "caption": "The whole 8 KB leaf page must eventually be written." },
    { "bars": [{ "label": "Logical change", "value": 0.02 }, { "label": "Leaf page", "value": 8 }, { "label": "Full-page image", "value": 8 }], "caption": "The first change after a checkpoint also logs a full 8 KB page image." },
    { "bars": [{ "label": "Logical change", "value": 0.02 }, { "label": "Leaf page", "value": 8 }, { "label": "Full-page image", "value": 8 }, { "label": "Split: 2 more", "value": 16 }], "highlight": ["Split: 2 more"], "caption": "A split writes a new leaf and the parent, adding two more pages." }
  ]
}
```

Notice that the logical change is too small to see on the chart. A table with five indexes multiplies this by six, once for the heap and once per index. That is why each extra index slows writes, and why lesson 23's LSM trees, which batch writes into large sequential files, exist.

## Worked example

You are sizing a primary-key index for an `events` table. Assumptions (illustrative):

- 500 million rows, `bigint` keys.
- PostgreSQL, 8 KB pages, about 20 bytes per entry, about 400 entries per full page.
- Leaves built at the default fillfactor 90, so about 360 entries each. Internal fan-out about 400.
- 20,000 lookups per second; SSD random read 0.1 ms.

**Step 1: leaf pages.** 500,000,000 / 360 ≈ 1,388,889 leaves. At 8 KB each: about 11.4 GB.

**Step 2: internal levels.** 1,388,889 / 400 ≈ 3,473 pages. 3,473 / 400 ≈ 8.7, so 9 pages. 9 fits in one root. Height = 4: root, 9, 3,473, 1,388,889.

**Step 3: check with the formula.** N / L = 1,388,889. log₄₀₀(1,388,889) = ln(1,388,889) / ln(400) ≈ 14.14 / 5.99 ≈ 2.36. ceil(2.36) = 3, so height = 1 + 3 = 4. It agrees.

**Step 4: memory for the upper levels.** 1 + 9 + 3,473 = 3,483 pages × 8 KB ≈ 28 MB. Keep that cached and every lookup reads at most one leaf from disk.

**Step 5: lookup cost.** If 70% of leaves are cached (8 GB of the 11.4 GB), 30% of lookups miss once: 20,000 × 0.3 = 6,000 random reads per second, 0.1 ms each. Compare the binary tree from the opening: 580,000 reads per second.

**Step 6: random versus sequential keys.** Now the team proposes random UUIDs as keys instead. Entries grow from 20 to about 28 bytes (16-byte `uuid` instead of 8-byte `bigint`), and random inserts settle leaves near 69% full rather than 90%. Leaves hold about (8,100 / 28) × 0.69 ≈ 200 entries. 500,000,000 / 200 = 2.5 million leaves, about 20 GB, nearly twice the size. And each insert lands on a random leaf, so with 8 GB cached, about 60% of inserts need a random read before they can write.

**Result.** The `bigint` index is 4 levels deep, needs 28 MB to keep its upper levels hot, and costs at most one read per lookup. The random-UUID version is the same height but nearly twice the size, and its inserts become random I/O once the index outgrows memory.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Narrow keys (`bigint`, `int`) | High fan-out, small index | Need a generator | Default for surrogate keys |
| Wide or composite keys | Cover more queries | Lower fan-out, bigger index | Queries filter on several columns |
| Random keys (UUIDv4) | No coordination to generate | Splits everywhere, 69% fill, random I/O | Must generate IDs on clients, table fits in RAM |
| Time-ordered keys (sequence, UUIDv7) | Rightmost inserts, dense pages | Hot rightmost page under heavy concurrency | Large append-heavy tables |
| Lower fillfactor | Fewer splits on updates and inserts in range | Bigger index, more pages to scan | Keys inserted in the middle of existing ranges |
| Eager merging | Index stays compact after deletes | More writes and locking | Large deletes without a rebuild window |

Failure modes to plan for:

- **Index larger than memory with random inserts.** Every insert reads a random leaf, and throughput drops to the device's random IOPS.
- **Bloat after range deletes.** Half-empty pages are not merged in PostgreSQL, so scans read more pages than needed until a `REINDEX`.
- **Hot rightmost leaf.** Thousands of concurrent inserts of increasing keys contend for one page. Batching or partitioning by time spreads the load.
- **Write amplification under many indexes.** Each insert updates the heap plus every index, each with its own page writes and WAL.

## Common mistakes

- **Thinking height grows quickly:** a fan-out in the hundreds means 3 or 4 levels for billions of keys. Compute it before blaming index depth for slowness.
- **Using wide text keys as primary keys:** they lower fan-out and are copied into every secondary index in clustered engines. Use a compact surrogate key and a unique index on the natural key.
- **Using random UUIDs on huge, insert-heavy tables without checking:** pages end up about 69% full and inserts become random I/O. Use time-ordered IDs when you can.
- **Expecting deletes to shrink an index:** most engines reclaim space lazily. Plan for `REINDEX` or `OPTIMIZE TABLE` after large purges, or partition and drop old partitions instead.
- **Adding an index for every query:** each one adds page writes and WAL on every insert and update. Check which indexes are used before adding more.

## In an interview

B-trees come up as "how does an index work?", "why is a lookup O(log n)?" or "why is our insert rate dropping as the table grows?"

A strong answer covers: nodes are pages, so fan-out is in the hundreds and height is 3 or 4; internal levels stay cached so a lookup costs about one disk read; inserts split full nodes, pushing a separator up, and only root splits add height; B+ trees keep data in linked leaves for range scans; and in-place page updates cause write amplification.

Likely follow-ups:

- **"How many levels for a billion rows?"** With fan-out about 400 and 360 keys per leaf: 1,000,000,000 / 360 ≈ 2.8 million leaves, about 6,900 pages above them, about 18 above that, then a root. Height 4.
- **"Why do random UUID primary keys hurt?"** Inserts land on random leaves, causing splits throughout the tree, pages near 69% full, and random reads once the index exceeds memory.
- **"How do readers avoid seeing a half-finished split?"** B-link trees add right links and high keys, so a reader that misses its key follows the right link instead of waiting on a lock.

## Practice

1. Keys are 16 bytes and each entry has 12 bytes of overhead, so each entry costs 28 bytes. A node holds about 8,100 usable bytes. Ignoring fillfactor, what is the fan-out, and what height do you need for 100 million keys?

> [!TIP]
> **Answer:** 8,100 / 28 ≈ 289 entries per node. Leaves: 100,000,000 / 289 ≈ 346,021. Next level: 346,021 / 289 ≈ 1,198. Next: 1,198 / 289 ≈ 4.1, so 5 pages. Then a root. Height 4. A height-3 tree holds at most 289³ ≈ 24 million keys, which is not enough.

2. In the split animation, insert 36 next. Where does it go, and does anything split?

> [!TIP]
> **Answer:** The root separators are 20, 33 and 40. 36 is between 33 and 40, so it goes to leaf C, which holds 33 and 35. C now holds 33, 35, 36: full but not over the limit of 3, so nothing splits.

3. Why does a B+ tree have higher fan-out than a classic B-tree with the same page size?

> [!TIP]
> **Answer:** Internal nodes of a B+ tree hold only separator keys and child pointers, not full entries, so more of them fit per page. Suffix truncation shortens separators further.

## Recap

- A B-tree node is one page, so fan-out is in the hundreds and height is `1 + ceil(log_f(N / L))`, usually 3 or 4.
- The upper levels are small enough to stay cached; a lookup costs about one leaf read.
- A full node splits in two and pushes a separator to its parent; only a root split adds a level, so all leaves stay at the same depth.
- Random inserts leave leaves about 69% full; increasing keys fill pages densely and keep the hot path small.
- B+ trees keep entries in linked leaves for range scans; B-link trees add right links and high keys for concurrency.
- In-place page writes, full-page images and splits make B-tree writes heavily amplified, multiplied by every index.

## Further reading

- [Comer, The Ubiquitous B-Tree (1979)](https://doi.org/10.1145/356770.356776): the classic survey of B-trees, B+ trees and their variants.
- [Lehman and Yao, Efficient Locking for Concurrent Operations on B-Trees (1981)](https://doi.org/10.1145/319628.319663): the B-link tree with right links and high keys.
- [PostgreSQL: B-Tree Indexes](https://www.postgresql.org/docs/current/btree.html): operator classes, deduplication and implementation notes.
- [PostgreSQL nbtree README](https://github.com/postgres/postgres/blob/master/src/backend/access/nbtree/README): how a production engine adapts Lehman and Yao.
- [MySQL: Configuring the Merge Threshold for Index Pages](https://dev.mysql.com/doc/refman/8.0/en/index-page-merge-threshold.html): how InnoDB merges underfull pages.
