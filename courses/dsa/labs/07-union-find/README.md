---
title: "Union-find"
slug: "07-union-find"
number: 7
afterLesson: "20-union-find"
summary: "Implement union-find with and without optimisations and measure the difference on large graphs."
estimatedMinutes: 30
status: "review"
---

## Goal

Union-find answers one question fast: are these two items in the same group? It stores each group as a tree in a `parent` list. Every item points to its parent, and the root names the group. `find(x)` walks up to the root. `union(a, b)` links one root under the other.

The cost of `find` is the length of that walk. Two small rules keep it short:

- **Union by rank:** link the shorter tree under the taller one, so trees grow tall only slowly.
- **Path compression:** after a `find`, point every node on the path straight at the root.

In this lab you count every parent link followed, for four variants, on random and adversarial workloads.

| Variant | Union rule | Compress paths | Worst-case cost per operation |
|---|---|---|---|
| naive | a's root under b's root | no | O(n) |
| rank | shorter under taller | no | O(log n) |
| compress | a's root under b's root | yes | O(log n) amortised |
| both | shorter under taller | yes | O(α(n)) amortised, effectively constant |

α is the inverse Ackermann function. It is at most 4 for any n you can store in memory.

It follows [Union-find](../../lessons/20-union-find/index.md).

```mermaid
flowchart LR
    A["find(x)"] --> B{"parent[x] == x?"}
    B -->|"no"| C["x = parent[x]"]
    C --> B
    B -->|"yes"| D["root found"]
    D --> E["Compress: point path at root"]
```

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/07-union-find
python3 union_find.py --test
```

Expected output:

```text
self-test passed: 4 variants on 300 random graphs; component counts and connected() match a BFS labelling
```

The brute force here is breadth-first search: it labels every vertex with a component number by walking the graph. For each of 300 random graphs, every variant must report the same number of components and answer 50 random `connected(a, b)` questions the same way as the BFS labels.

## Steps

1. **Trace five items.**

   ```bash
   python3 union_find.py --demo
   ```

   Expected output (real run):

   ```text
   Tiny trace: naive linking, unions (0,1) (1,2) (2,3) (3,4), then find(0)
     union(0,1)  parent = [1, 1, 2, 3, 4]
     union(1,2)  parent = [1, 2, 2, 3, 4]
     union(2,3)  parent = [1, 2, 3, 3, 4]
     union(3,4)  parent = [1, 2, 3, 4, 4]
     path from 0: 0 -> 1 -> 2 -> 3 -> 4  (depth 4)
     find(0) with path compression, parent = [4, 4, 4, 4, 4]  (depth 1)

   Same unions with union by rank:
     union(0,1)  parent = [0, 0, 2, 3, 4]  rank = [1, 0, 0, 0, 0]
     union(1,2)  parent = [0, 0, 0, 3, 4]  rank = [1, 0, 0, 0, 0]
     union(2,3)  parent = [0, 0, 0, 0, 4]  rank = [1, 0, 0, 0, 0]
     union(3,4)  parent = [0, 0, 0, 0, 0]  rank = [1, 0, 0, 0, 0]
     max depth 1
   ```

   Read `parent[i]` as "i points to". Naive linking built the path 0 → 1 → 2 → 3 → 4. One `find(0)` with compression flattened it in a single pass. Union by rank never let it grow: each single item joined under the existing root 0, because a rank-0 tree always goes under a rank-1 tree.

2. **Race the four variants on a random graph.** The workload is 20,000 random unions, then 20,000 random `connected` queries, on 20,000 items.

   ```bash
   python3 union_find.py
   ```

   Expected output (real run; link counts are exact for seed 13, times are machine-dependent):

   ```text
   workload=random  n=20,000  operations=40,000  (steps are exact; times are machine-dependent)
   variant    links followed        per op   max depth  components        time
   ---------- -------------- ------------- ----------- ----------- -----------
   naive          53,241,270       1331.03        2055       3,277   2353.6 ms
   rank              115,367          2.88           6       3,277     18.1 ms
   compress          115,756          2.89           3       3,277     18.1 ms
   both               65,571          1.64           3       3,277     15.2 ms
   all variants agree on components and connected() answers: yes
   ```

   Every variant gives the same answers; only the work differs. The naive version follows 1,331 links per operation, because random unions keep hanging big trees under single items, and its deepest path reaches 2,055. Either optimisation alone cuts the work by about 460×. Together they reach 1.64 links per operation.

3. **Scale up the good variants by 20×.**

   ```bash
   python3 union_find.py --variants rank,compress,both --n 400000 --m 400000
   ```

   Expected output (real run, machine-dependent times):

   ```text
   workload=random  n=400,000  operations=800,000  (steps are exact; times are machine-dependent)
   variant    links followed        per op   max depth  components        time
   ---------- -------------- ------------- ----------- ----------- -----------
   rank            2,275,859          2.84           7      64,709    535.1 ms
   compress        2,616,878          3.27           4      64,709    543.6 ms
   both            1,307,165          1.63           4      64,709    446.9 ms
   all variants agree on components and connected() answers: yes
   ```

   The input is 20 times larger and the cost per operation barely moved: 2.88 to 2.84 for rank, 1.64 to 1.63 for both. That flat column is what "nearly constant amortised time" looks like.

## Break it

1. **Double n for the naive variant.**

   ```bash
   python3 union_find.py --variants naive --n 40000 --m 40000
   ```

   Expected output (real run; this one takes 10 to 15 seconds on the test machine):

   ```text
   workload=random  n=40,000  operations=80,000  (steps are exact; times are machine-dependent)
   variant    links followed        per op   max depth  components        time
   ---------- -------------- ------------- ----------- ----------- -----------
   naive         215,674,367       2695.93        4087       6,435   9720.2 ms
   ```

   Twice the items, four times the links (53 million to 216 million): the naive structure is quadratic overall. Kruskal's algorithm on a graph with a million edges would never finish with it.

2. **Feed it a chain.** The `chain` workload calls `union(i, i + 1)` for every i, in order, then runs 5,000 random queries. This is a natural input: adding the edges of a path, or merging adjacent time buckets.

   ```bash
   python3 union_find.py --workload chain --n 5000 --m 5000
   ```

   Expected output (real run, machine-dependent times):

   ```text
   workload=chain  n=5,000  operations=9,999  (steps are exact; times are machine-dependent)
   variant    links followed        per op   max depth  components        time
   ---------- -------------- ------------- ----------- ----------- -----------
   naive          25,074,066       2507.66        4999           1   1074.1 ms
   rank               14,998          1.50           1           1      3.1 ms
   compress           14,996          1.50           2           1      3.1 ms
   both               14,998          1.50           1           1      3.2 ms
   ```

   Naive linking turns 5,000 items into one path of depth 4,999, so every query walks about half of it. Each optimisation alone removes the problem here. Union by rank never builds the path. Path compression builds it, but flattens it on the first query that walks it.

## Questions

1. In step 2, "compress" has max depth 3 but "rank" has 6. Why is the compressed forest flatter, even though it uses the naive linking rule?
2. Union by rank alone guarantees depth at most log₂ n. Explain why in two sentences, using the fact that a root's rank goes up only when two trees of equal rank merge.
3. Why does the code walk the path twice in `find` (once to find the root, once to compress)? Could one pass work?
4. Kruskal's minimum spanning tree algorithm sorts the edges and then calls `union` for each one. With both optimisations, which step dominates the running time?
5. Union-find cannot split a group once it is merged. Name a problem where that limitation matters, and what you might use instead.

## Solution notes

1. Every query in the workload calls `find` twice, and each `find` flattens the path it walks. The deep paths that naive linking creates are flattened as soon as they are used. Union by rank never creates deep paths, but it also never removes depth once it exists.
2. A tree of rank r has at least 2^r nodes, because rank r is reached only by merging two trees of rank r − 1. With n nodes, r ≤ log₂ n, and depth never exceeds rank.
3. The second pass needs to know the root before it can point nodes at it. One-pass variants exist: **path halving** makes every node on the path point to its grandparent as you walk. It gives the same amortised bound with a simpler loop.
4. Sorting the edges, O(E log E). The unions together cost O(E α(V)), which is effectively linear.
5. A social graph where friendships can end, or a network where links fail. Union-find would need a full rebuild after each deletion. Alternatives include rebuilding from scratch periodically, processing deletions offline in reverse as additions, or a dynamic connectivity structure, which is much more complex.
