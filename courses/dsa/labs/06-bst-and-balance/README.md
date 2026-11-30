---
title: "Binary search trees and balance"
slug: "06-bst-and-balance"
number: 6
afterLesson: "17-binary-search-trees"
summary: "Insert sorted and random keys into a BST, measure height, then compare with a balanced tree."
estimatedMinutes: 30
status: "review"
---

## Goal

A binary search tree finds a key by walking from the root, going left for smaller keys and right for larger ones. Every operation costs one step per level, so the cost is the tree's **height**. A plain BST does nothing to control its height. The order you insert keys decides the shape.

In this lab you insert the same keys into a plain BST and into an AVL tree, a BST that rotates nodes after each insert so the two subtrees of any node differ in height by at most 1. You will:

- draw both trees for 7 keys and see the plain one turn into a linked list;
- measure height for random, sorted, nearly sorted and zigzag insert orders;
- turn the rotations off and watch the AVL tree degrade, and its recursive insert crash.

| Insert order | Plain BST height | AVL height |
|---|---|---|
| Random | O(log n) on average | at most about 1.44 log₂ n |
| Sorted or reversed | n | at most about 1.44 log₂ n |

It follows [Binary search trees](../../lessons/17-binary-search-trees/index.md).

```mermaid
flowchart LR
    A["Insert like a BST"] --> B["Update heights on the way up"]
    B --> C{"Height gap > 1?"}
    C -->|"no"| D["Done"]
    C -->|"yes, outer side"| E["Single rotation"]
    C -->|"yes, inner side"| F["Double rotation"]
    E --> D
    F --> D
```

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/06-bst-and-balance
python3 bst.py --test
```

Expected output:

```text
self-test passed: 300 random key sets; in-order walks match sorted(set(keys)), search matches a Python set, AVL balance and height bound hold
```

For 300 random key sets, the test checks four things. An in-order walk of each tree equals `sorted(set(keys))`. Searching for every key from −1 to 81 agrees with a Python `set`. Every AVL node is balanced and stores its correct height. The AVL height stays under 1.45 log₂(n + 2).

The plain BST uses loops. The AVL insert is recursive, which is the usual way to write it. Break it 1 shows why that matters.

## Steps

1. **Draw both trees for 7 keys.**

   ```bash
   python3 bst.py --draw 7
   ```

   Expected output (real run, seed 17). The tree is drawn sideways: the root is at the left margin, right children are above their parent and left children below.

   ```text
   order=sorted  keys=[1, 2, 3, 4, 5, 6, 7]

   plain BST (height 7):
                                 /-- 7
                           /-- 6
                     /-- 5
               /-- 4
         /-- 3
   /-- 2
   1

   AVL (height 3, 4 rotations):
         /-- 7
   /-- 6
   |     \-- 5
   4
   |     /-- 3
   \-- 2
         \-- 1

   order=random  keys=[6, 1, 2, 7, 3, 4, 5]

   plain BST (height 6):
   /-- 7
   6
   |                       /-- 5
   |                 /-- 4
   |           /-- 3
   |     /-- 2
   \-- 1

   AVL (height 4, 4 rotations):
         /-- 7
   /-- 6
   |     |     /-- 5
   |     \-- 4
   3
   \-- 2
         \-- 1
   ```

   With sorted keys, every new key is larger than everything so far, so it always goes right. The plain BST is a linked list of height 7, and finding 7 takes 7 steps. The AVL tree is perfect: height 3.

   The random order shows two more things. Random does not guarantee a good shape for small n: this shuffle happens to produce height 6. And AVL does not promise a perfect tree, only a bounded one. Height 4 is allowed for 7 nodes because every node's subtrees still differ by at most 1.

2. **Measure height at scale.**

   ```bash
   python3 bst.py
   ```

   Expected output (real run, seed 17):

   ```text
   Height in nodes (perfectly balanced = ceil(log2(n+1))). Built from the same keys.
   order                n      BST      AVL   minimum   rotations
   -------------- ------- -------- -------- --------- -----------
   random             100       13        8         7          71
   random           1,000       21       12        10         727
   random           4,000       29       14        12       2,889

   sorted             100      100        7         7          93
   sorted           1,000    1,000       10        10         990
   sorted           4,000    4,000       12        12       3,988
   ```

   For random keys the plain BST is about twice the minimum height and grows with log n. That is fine in practice. For sorted keys its height equals n. The AVL tree stays within a few levels of the minimum for both orders. It pays with rotations: about one for each sorted insert, fewer for random ones. A rotation changes three pointers, so it is cheap.

3. **Try realistic bad orders.** Real data is rarely perfectly sorted. It is often **almost** sorted: timestamps that arrive slightly out of order, or IDs from a counter.

   ```bash
   python3 bst.py --order nearly-sorted --order zigzag --sizes 1000,4000
   ```

   Expected output (real run):

   ```text
   order                n      BST      AVL   minimum   rotations
   -------------- ------- -------- -------- --------- -----------
   nearly-sorted    1,000      190       11        10       1,155
   nearly-sorted    4,000      269       14        12       4,712

   zigzag           1,000    1,000       12        10       1,605
   zigzag           4,000    4,000       15        12       6,475
   ```

   "Nearly sorted" swaps 5% of the keys at random positions, and the plain BST is still about 20 times taller than needed. Zigzag inserts 1, n, 2, n−1, …, which looks mixed up but still builds a path of height n. You cannot judge an insert order by eye. A self-balancing tree means you do not have to.

4. **Measure what height costs.**

   ```bash
   python3 bst.py --search-cost 4000
   ```

   Expected output (real run, machine-dependent times):

   ```text
   Sorted inserts, n = 4,000 (times are machine-dependent):
   tree       build time   avg nodes per search
   BST          654.7 ms                 1988.2
   AVL           33.2 ms                   11.0
   ```

   With sorted inserts, building the plain BST costs 1 + 2 + … + n ≈ n²/2 steps, and a search visits about n/2 nodes on average. The AVL tree visits 11. The node counts are exact for this seed; only the times depend on the machine.

## Break it

1. **Turn off the rotations.** The AVL code still inserts and updates heights, but never rotates.

   ```bash
   python3 bst.py --no-rebalance --order sorted --order random --sizes 100,1000,4000
   ```

   Expected output (real run):

   ```text
   order                n      BST      AVL   minimum   rotations
   -------------- ------- -------- -------- --------- -----------
   sorted             100      100      100         7           0
   sorted           1,000    1,000    CRASH        10           0
   sorted           4,000    4,000    CRASH        12           0

   random             100       13       13         7           0
   random           1,000       21       21        10           0
   random           4,000       29       29        12           0

   CRASH = RecursionError: the recursive AVL insert went deeper than Python's recursion limit (1000).
   ```

   Without rotations, the AVL tree is the same shape as the plain BST. On sorted input the recursive insert also crashes: Python allows about 1,000 nested calls by default, and the recursion depth equals the height. Balance is what keeps a recursive tree algorithm safe to run. The balanced AVL tree in step 2 needed only 12 levels for 4,000 keys.

2. **Draw the unbalanced version.**

   ```bash
   python3 bst.py --draw 7 --order sorted --no-rebalance
   ```

   Expected output (real run, last part):

   ```text
   AVL (height 7, 0 rotations):
                                 /-- 7
                           /-- 6
                     /-- 5
               /-- 4
         /-- 3
   /-- 2
   1
   ```

   The "AVL" tree is now the same staircase as the plain BST. The height bookkeeping alone does nothing; the rotations do the work.

3. **Grow the sorted case.**

   ```bash
   python3 bst.py --order sorted --sizes 1000,2000,4000
   ```

   Expected output (real run):

   ```text
   order                n      BST      AVL   minimum   rotations
   -------------- ------- -------- -------- --------- -----------
   sorted           1,000    1,000       10        10         990
   sorted           2,000    2,000       11        11       1,989
   sorted           4,000    4,000       12        12       3,988
   ```

   The plain BST height doubles each time n doubles. The AVL height grows by one. Now double the search-cost run from step 4:

   ```bash
   python3 bst.py --search-cost 8000
   ```

   ```text
   Sorted inserts, n = 8,000 (times are machine-dependent):
   tree       build time   avg nodes per search
   BST         2690.0 ms                 3975.8
   AVL           81.1 ms                   12.0
   ```

   The plain BST build time grew about 4× (654.7 ms to 2,690 ms on the test machine), the n² signature from lab 1. The AVL build grew about 2.4×, the n log n signature.

## Questions

1. Which insert order of the keys 1 to 7 gives a plain BST of height 3? Is it unique?
2. In step 2, the random BST with 4,000 keys has height 29, but the average search visits far fewer nodes. Why can both be true?
3. Why does an AVL insert need at most one single or double rotation, even though heights change all the way up to the root?
4. A database index uses a B-tree, not an AVL tree. What does a B-tree change, and why does it matter on disk?
5. You must keep a BST but cannot change its code. How can you protect it from sorted input?

## Solution notes

1. Insert 4 first, then 2 and 6 in either order, then 1, 3, 5 and 7 in any order, as long as each node comes after its parent. Many orders work (80 of the 5,040), and none of them is sorted.
2. Height is the deepest path, while search cost depends on average depth. In a random BST most nodes sit at moderate depth (about 1.39 log₂ n on average), and only a few form the deepest path.
3. Insertion raises a subtree's height by at most 1. The rotation at the lowest unbalanced node returns that subtree to the height it had before the insert, so no node above it changes height or becomes unbalanced.
4. A B-tree node holds hundreds of keys and has hundreds of children, so the tree is only 3 or 4 levels deep for millions of keys. Each level is one disk page read, so fewer levels means fewer slow reads. The databases course covers this in its B-tree lab.
5. Shuffle the keys before inserting them, if you have them all up front. A random order gives O(log n) expected height. If keys arrive one at a time, you need a balancing tree (AVL, red-black) or a randomised one such as a treap.
