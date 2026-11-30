---
title: "Binary search trees"
slug: "17-binary-search-trees"
number: 17
module: "trees"
summary: "Search, insert, delete and validation on binary search trees, and why balance decides their cost."
objectives:
  - "Implement BST search, insert and all three delete cases"
  - "Validate a BST with range bounds"
  - "Explain how AVL and red-black trees bound the height, and what that does to cost"
prerequisites: ["09-binary-search", "16-binary-trees-and-traversals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Guibas and Sedgewick, A dichromatic framework for balanced trees (FOCS 1978)"
    url: "https://doi.org/10.1109/SFCS.1978.3"
  - title: "Python documentation: bisect"
    url: "https://docs.python.org/3/library/bisect.html"
---

## Why this matters

A game server keeps 1 million player ratings and needs three things all day: add a new rating, remove a rating, and answer "who is rated between 1,500 and 1,520?" for matchmaking.

A hash set adds and removes in O(1), but it has no order, so the range question means scanning all 1 million entries. A sorted array answers the range question with binary search in about 20 comparisons, but each insert or delete shifts on average half the array: 500,000 element moves.

A **binary search tree (BST)** does all three in time proportional to its height. If the tree is balanced, that height is about log₂ 1,000,000 ≈ 20, so an insert, a delete or the start of a range query costs about 20 steps. If the tree is not balanced, the same operations can cost 1 million steps. This lesson shows how the operations work, how to check that a tree really is a BST, and what keeps the height small.

## Mental model

A BST is binary search frozen into pointers. Each node holds a key, and the **BST property** holds at every node:

- every key in the left subtree is smaller than the node's key, and
- every key in the right subtree is larger.

```mermaid
flowchart TD
    R["50"] -->|"smaller"| A["30"]
    R -->|"larger"| B["70"]
    A --> C["20"]
    A --> D["40"]
    B --> E["60"]
    B --> F["80"]
```

Notice that the root splits the keys like the middle element in binary search: everything under 30 is below 50, everything under 70 is above 50. One comparison at each level throws away a whole subtree. That is why every operation costs O(h), where h is the height.

It also means an **in-order traversal** (left, node, right) reads the keys in sorted order: 20, 30, 40, 50, 60, 70, 80. Lesson 16 used that order; here it becomes the definition of correctness.

This course assumes distinct keys. To store duplicates, keep a count in each node or pick one side for equal keys and use it consistently.

## Search and insert

To **search**, start at the root. If the key matches, stop. If it is smaller, go left; if larger, go right. Falling off the tree (reaching `None`) means the key is absent.

To **insert**, search for the key. The `None` you fall off is exactly the slot where the new key belongs, so hang a new leaf there. Existing nodes never move.

```python
from typing import Optional


class Node:
    def __init__(self, key, left=None, right=None):
        self.key = key
        self.left = left
        self.right = right


def search(root: Optional[Node], key) -> Optional[Node]:
    node = root
    while node and node.key != key:
        node = node.left if key < node.key else node.right
    return node


def insert(root: Optional[Node], key) -> Node:
    """Insert key and return the (possibly new) root. Duplicates are ignored."""
    if root is None:
        return Node(key)
    if key < root.key:
        root.left = insert(root.left, key)
    elif key > root.key:
        root.right = insert(root.right, key)
    return root


def inorder(node: Optional[Node]) -> list:
    return inorder(node.left) + [node.key] + inorder(node.right) if node else []


def build(keys) -> Optional[Node]:
    root = None
    for k in keys:
        root = insert(root, k)
    return root


root = build([50, 30, 70, 20, 40, 60, 80])
assert search(root, 60).key == 60 and search(root, 65) is None
```

Both cost **O(h) time**: one comparison per level. Search uses O(1) extra space. The recursive insert uses O(h) stack; a loop version that tracks the parent uses O(1).

Here is insert 45 on the tree above:

```anim
{
  "type": "graph",
  "title": "BST insert 45",
  "nodes": [
    {"id": "n50", "label": "50", "col": 3, "row": 0},
    {"id": "n30", "label": "30", "col": 1, "row": 1},
    {"id": "n20", "label": "20", "col": 0, "row": 2},
    {"id": "n40", "label": "40", "col": 1, "row": 2},
    {"id": "n45", "label": "45", "col": 2, "row": 3},
    {"id": "n70", "label": "70", "col": 4, "row": 1},
    {"id": "n60", "label": "60", "col": 4, "row": 2},
    {"id": "n80", "label": "80", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "n50", "to": "n30"},
    {"from": "n30", "to": "n20"},
    {"from": "n30", "to": "n40"},
    {"from": "n40", "to": "n45"},
    {"from": "n50", "to": "n70"},
    {"from": "n70", "to": "n60"},
    {"from": "n70", "to": "n80"}
  ],
  "frames": [
    {"active": [], "muted": ["n45"], "status": {"n45": "not yet"}, "caption": "Insert 45. The faded box marks the empty slot it will fill."},
    {"active": ["n50"], "muted": ["n45"], "status": {"n45": "not yet", "n50": "45 < 50"}, "caption": "Compare 45 with 50: go left."},
    {"active": ["n30"], "muted": ["n45"], "status": {"n45": "not yet", "n30": "45 > 30"}, "caption": "Compare 45 with 30: go right.", "edges": [["n50", "n30"]]},
    {"active": ["n40"], "muted": ["n45"], "status": {"n45": "not yet", "n40": "45 > 40"}, "caption": "Compare 45 with 40: go right.", "edges": [["n30", "n40"]]},
    {"active": ["n45"], "edges": [["n40", "n45"]], "status": {"n45": "new"}, "caption": "40 has no right child, so 45 becomes it. Three comparisons, one per level."}
  ]
}
```

Notice that the path 50, 30, 40 is the same path a search for 45 would take. The new node always becomes a leaf, and nothing else changes.

```python
root = insert(root, 45)
assert inorder(root) == [20, 30, 40, 45, 50, 60, 70, 80]
assert root.left.right.right.key == 45      # 50 -> 30 -> 40 -> 45
```

## Delete: three cases

Deleting is the one operation that needs care, because removing a node must keep the BST property for everything that remains. First search for the key. Then what you do depends on how many children the node has. All three examples below start from the 8-node tree after inserting 45.

### Case 1: a leaf

A leaf has no children, so nothing depends on it. Set its parent's pointer to `None`.

```anim
{
  "type": "graph",
  "title": "BST delete, case 1: a leaf",
  "nodes": [
    {"id": "n50", "label": "50", "col": 3, "row": 0},
    {"id": "n30", "label": "30", "col": 1, "row": 1},
    {"id": "n20", "label": "20", "col": 0, "row": 2},
    {"id": "n40", "label": "40", "col": 1, "row": 2},
    {"id": "n45", "label": "45", "col": 2, "row": 3},
    {"id": "n70", "label": "70", "col": 4, "row": 1},
    {"id": "n60", "label": "60", "col": 4, "row": 2},
    {"id": "n80", "label": "80", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "n50", "to": "n30"},
    {"from": "n30", "to": "n20"},
    {"from": "n30", "to": "n40"},
    {"from": "n40", "to": "n45"},
    {"from": "n50", "to": "n70"},
    {"from": "n70", "to": "n60"},
    {"from": "n70", "to": "n80"}
  ],
  "frames": [
    {"active": [], "caption": "Delete 20 from the tree."},
    {"active": ["n50"], "status": {"n50": "20 < 50"}, "caption": "Compare 20 with 50: go left."},
    {"active": ["n30"], "status": {"n30": "20 < 30"}, "caption": "Compare 20 with 30: go left.", "edges": [["n50", "n30"]]},
    {"active": ["n20"], "status": {"n20": "leaf"}, "caption": "Found 20. It has no children: case 1, a leaf.", "edges": [["n30", "n20"]]},
    {"active": ["n30"], "muted": ["n20"], "status": {"n20": "removed"}, "caption": "Set 30's left pointer to None. Nothing else moves."}
  ]
}
```

Notice that only one pointer changes: 30's left.

### Case 2: one child

The node has exactly one subtree. Every key in that subtree already sits on the correct side of the node's parent, because it was placed there by the same comparisons. So the parent can point straight at the child, and the whole subtree moves up one level.

```anim
{
  "type": "graph",
  "title": "BST delete, case 2: one child",
  "nodes": [
    {"id": "n50", "label": "50", "col": 3, "row": 0},
    {"id": "n30", "label": "30", "col": 1, "row": 1},
    {"id": "n20", "label": "20", "col": 0, "row": 2},
    {"id": "n40", "label": "40", "col": 1, "row": 2},
    {"id": "n45", "label": "45", "col": 2, "row": 3},
    {"id": "n70", "label": "70", "col": 4, "row": 1},
    {"id": "n60", "label": "60", "col": 4, "row": 2},
    {"id": "n80", "label": "80", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "n50", "to": "n30"},
    {"from": "n30", "to": "n20"},
    {"from": "n30", "to": "n40"},
    {"from": "n40", "to": "n45"},
    {"from": "n50", "to": "n70"},
    {"from": "n70", "to": "n60"},
    {"from": "n70", "to": "n80"}
  ],
  "frames": [
    {"active": [], "caption": "Delete 40 from the tree."},
    {"active": ["n50"], "status": {"n50": "40 < 50"}, "caption": "Compare 40 with 50: go left."},
    {"active": ["n30"], "status": {"n30": "40 > 30"}, "caption": "Compare 40 with 30: go right.", "edges": [["n50", "n30"]]},
    {"active": ["n40"], "status": {"n40": "one child"}, "caption": "Found 40. It has exactly one child, 45: case 2.", "edges": [["n30", "n40"]]},
    {"active": ["n30", "n45"], "muted": ["n40"], "status": {"n40": "removed", "n45": "child of 30"}, "caption": "Point 30 straight at 45. The whole subtree moves up one level."}
  ]
}
```

Notice that 45 ends up as 30's right child. It is larger than 30 and smaller than 50, exactly as before, so the property still holds.

### Case 3: two children

Now no single child can take the node's place, because both subtrees need a parent. The fix is to replace the node's key with the next key in sorted order, its **in-order successor**: the smallest key in the right subtree. To find it, step right once, then go left until you cannot. The successor has no left child (otherwise that child would be smaller), so removing it from its old place is case 1 or case 2.

```anim
{
  "type": "graph",
  "title": "BST delete, case 3: two children",
  "nodes": [
    {"id": "n50", "label": "50", "col": 3, "row": 0},
    {"id": "n30", "label": "30", "col": 1, "row": 1},
    {"id": "n20", "label": "20", "col": 0, "row": 2},
    {"id": "n40", "label": "40", "col": 1, "row": 2},
    {"id": "n45", "label": "45", "col": 2, "row": 3},
    {"id": "n70", "label": "70", "col": 4, "row": 1},
    {"id": "n60", "label": "60", "col": 4, "row": 2},
    {"id": "n80", "label": "80", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "n50", "to": "n30"},
    {"from": "n30", "to": "n20"},
    {"from": "n30", "to": "n40"},
    {"from": "n40", "to": "n45"},
    {"from": "n50", "to": "n70"},
    {"from": "n70", "to": "n60"},
    {"from": "n70", "to": "n80"}
  ],
  "frames": [
    {"active": [], "caption": "Delete 50 from the tree."},
    {"active": ["n50"], "status": {"n50": "two children"}, "caption": "Found 50 with two children: case 3. Find its in-order successor."},
    {"active": ["n70"], "edges": [["n50", "n70"]], "status": {"n50": "target"}, "caption": "Step right once to 70, then go left as far as possible."},
    {"active": ["n60"], "edges": [["n70", "n60"]], "status": {"n50": "target"}, "caption": "Go left to 60."},
    {"active": ["n50", "n60"], "status": {"n50": "now 60", "n60": "successor"}, "caption": "60 has no left child, so it is the successor. Copy 60 into the target."},
    {"active": ["n50"], "muted": ["n60"], "status": {"n50": "now 60", "n60": "removed"}, "caption": "Delete the old 60. It is a leaf, so its parent link becomes empty."}
  ]
}
```

Notice why 60 is safe at the top: it is larger than everything on the left (because it came from the right subtree) and smaller than everything left on the right (because it was the minimum there). The in-order predecessor, the largest key in the left subtree, works just as well.

```mermaid
flowchart TD
    S["Search for key"] --> F{"Children?"}
    F -->|"0"| L["Case 1: parent pointer = None"]
    F -->|"1"| O["Case 2: parent points to the child"]
    F -->|"2"| T["Case 3: copy successor key here"]
    T --> D["Delete successor from right subtree"]
    D --> X["Successor has no left child: case 1 or 2"]
```

Notice that case 3 always reduces to one of the simpler cases, so the code needs only one recursive call to finish.

```python
def delete(root: Optional[Node], key) -> Optional[Node]:
    """Delete key if present and return the new subtree root."""
    if root is None:
        return None
    if key < root.key:
        root.left = delete(root.left, key)
    elif key > root.key:
        root.right = delete(root.right, key)
    elif root.left is None:          # case 1 or 2: no left child
        return root.right
    elif root.right is None:         # case 2: only a left child
        return root.left
    else:                            # case 3: two children
        succ = root.right
        while succ.left:
            succ = succ.left
        root.key = succ.key
        root.right = delete(root.right, succ.key)
    return root


for k in (20, 40, 50):
    t = build([50, 30, 70, 20, 40, 60, 80, 45])
    t = delete(t, k)
    assert inorder(t) == sorted({20, 30, 40, 45, 50, 60, 70, 80} - {k})
t = build([50, 30, 70, 20, 40, 60, 80, 45])
t = delete(t, 50)
assert t.key == 60 and t.right.left is None    # 60 moved to the root
assert delete(None, 5) is None
```

Delete is **O(h) time**: one search path down to the node, then at most one more path down to the successor. The recursion adds O(h) stack.

## Validating a BST

A classic interview question hands you a binary tree and asks whether it is a valid BST. The tempting check, "each node's left child is smaller and right child is larger", is wrong. In the tree below every parent-child pair passes, but 55 sits in the left subtree of 50 even though it is larger.

```mermaid
flowchart TD
    A["50"] --> B["30"]
    A --> C["70"]
    B --> D["20"]
    B --> E["55: larger than 30, but left of 50"]
```

Notice that the violation is between a node and an ancestor two levels up. A local check cannot see it.

The fix is to pass down the allowed range. The root may hold anything. Going left tightens the upper bound to the parent's key; going right tightens the lower bound.

```python
def is_bst(node: Optional[Node], lo=None, hi=None) -> bool:
    if node is None:
        return True
    if (lo is not None and node.key <= lo) or (hi is not None and node.key >= hi):
        return False
    return is_bst(node.left, lo, node.key) and is_bst(node.right, node.key, hi)


bad = Node(50, Node(30, Node(20), Node(55)), Node(70))
assert not is_bst(bad)
assert is_bst(build([50, 30, 70, 20, 40, 60, 80, 45]))
```

This is **O(n) time and O(h) space**: every node is checked once against two numbers. An equivalent approach walks the tree in order and checks that each key is larger than the previous one. Using `None` for "no bound" instead of a sentinel like 0 or `float("inf")` avoids bugs when keys can be any value, including strings.

## Balance and why it decides the cost

Every operation above costs O(h). The catch is that h depends on the order of inserts, not on the number of keys.

| Insert order of 1 to 7 | Shape | Height (edges) |
|---|---|---|
| 4, 2, 6, 1, 3, 5, 7 | Perfect | 2 |
| Random order | Bushy, usually | Typically a few levels more than log₂ n |
| 1, 2, 3, 4, 5, 6, 7 | Chain to the right | 6 |

```mermaid
flowchart LR
    subgraph sorted["Inserted 1 to 5 in order"]
        A1["1"] --> A2["2"] --> A3["3"] --> A4["4"] --> A5["5"]
    end
    subgraph mixed["Inserted 3, 2, 4, 1, 5"]
        B3["3"] --> B2["2"]
        B3 --> B4["4"]
        B2 --> B1["1"]
        B4 --> B5["5"]
    end
```

Notice that the same keys give a height of 4 or 2 depending only on order. Sorted input, which is common in practice (timestamps, auto-increment IDs), produces the worst case: a linked list with O(n) operations. Inserting 1 million sorted keys this way costs about n²/2 = 500 billion comparisons in total.

A **self-balancing BST** fixes this by restructuring the tree after inserts and deletes so the height stays O(log n) no matter the order. The tool is a **rotation**: a constant-time local change of three pointers that lifts one child above its parent while keeping the in-order sequence, and therefore the BST property, intact.

Two classic designs:

- **AVL trees** (Adelson-Velsky and Landis, 1962) keep the heights of every node's two subtrees within 1 of each other. After an insert or delete, they walk back up and rotate where the difference reaches 2. The height of an AVL tree with n nodes is at most about 1.44 log₂ n. For 1 million keys that is about 29 levels, against about 20 for a perfect tree.
- **Red-black trees** (Guibas and Sedgewick, 1978) colour each node red or black and keep two rules: no red node has a red child, and every path from a node down to an empty child crosses the same number of black nodes. Those rules force the longest path to be at most twice the shortest, giving a height of at most 2 log₂(n + 1). CLRS proves this bound. For 1 million keys that is at most about 40 levels.

AVL trees are more strictly balanced, so lookups are slightly faster; red-black trees do fewer rotations per update, so writes are slightly cheaper. Many standard libraries use red-black trees for their ordered maps, for example C++ `std::map` in common implementations and Java's `TreeMap`. Python has no built-in balanced BST. In Python the usual answer is a sorted list with the `bisect` module for small or read-heavy data, or a third-party sorted container library. Neither AVL nor red-black is expected as a full implementation in a 45-minute interview, but you should know what they guarantee.

## Worked example

**Problem.** A matchmaking service stores player ratings in a BST. Return every rating in the range [1,500, 1,520], in sorted order, without visiting the whole tree.

Assume the tree is balanced, holds n = 1,000,000 ratings, and k = 40 ratings fall in the range. Ratings are distinct for this example.

**Step 1: the naive approach.** In-order traversal of the whole tree, keeping keys in range. That is O(n): 1 million visits to return 40 keys.

**Step 2: prune with the BST property.** At a node with key x:

- if x > lo, the left subtree may contain keys in range, so recurse left;
- if lo ≤ x ≤ hi, emit x (between the two recursive calls, so the output stays sorted);
- if x < hi, the right subtree may contain keys in range, so recurse right.

If x < lo, the entire left subtree is smaller still, so it is skipped. If x > hi, the entire right subtree is skipped.

**Step 3: code.**

```python
def range_keys(node: Optional[Node], lo, hi, out: list) -> list:
    if node is None:
        return out
    if node.key > lo:
        range_keys(node.left, lo, hi, out)
    if lo <= node.key <= hi:
        out.append(node.key)
    if node.key < hi:
        range_keys(node.right, lo, hi, out)
    return out


ratings = build([1510, 1490, 1530, 1480, 1500, 1520, 1540, 1505, 1515])
assert range_keys(ratings, 1500, 1520, []) == [1500, 1505, 1510, 1515, 1520]
assert range_keys(ratings, 1600, 1700, []) == []
```

**Step 4: trace the small tree.** On the 9-node example, with range [1,500, 1,520]:

| Node | Go left? | Emit? | Go right? |
|---|---|---|---|
| 1510 | yes, 1510 > 1500 | yes | yes, 1510 < 1520 |
| 1490 | no, 1490 < 1500 | no, below range | yes |
| 1500 | no, 1500 = lo | yes | yes |
| 1505 | yes (empty) | yes | yes (empty) |
| 1530 | yes | no, above range | no, 1530 > 1520 |
| 1520 | yes | yes | no, 1520 = hi |
| 1515 | yes (empty) | yes | yes (empty) |

Two nodes are never visited. 1480 is skipped because at 1490 everything to the left is already below the range. 1540 is skipped because at 1530 everything to the right is above it. The output comes out sorted because each key is emitted between its left and right calls.

**Step 5: cost.** The search visits the nodes in the output plus at most two root-to-leaf boundary paths, one along lo and one along hi. That is **O(h + k) time**. For the balanced million-key tree: about 2 × 20 + 40 = 80 node visits instead of 1,000,000. On a degenerate tree h is n, so balance is what makes this fast. Space is O(h) for recursion plus O(k) for the output.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Hash set or dict | O(1) average insert, delete, lookup | No order: range, min, max and successor need O(n) | You only need membership |
| Sorted array with binary search | 20 comparisons for 1M keys; compact; cache-friendly | O(n) insert and delete from shifting | Data is mostly read, or built once |
| Plain BST | Simple; O(log n) on random inserts | O(n) per operation on sorted or adversarial input | Teaching, or keys known to arrive in random order |
| Balanced BST (AVL, red-black) | O(log n) worst case for everything, ordered | More code; rotations; pointer overhead per node | Frequent inserts and deletes plus order queries |

Failure modes:

- **Sorted input.** Timestamps or increasing IDs fed to a plain BST make a chain, and every operation becomes linear. This is the most common real-world way a BST fails.
- **Many deletes with a fixed rule.** Always taking the successor in case 3 can skew a tree over long runs of random inserts and deletes. Balanced trees avoid the issue.
- **Mutable keys.** Changing a key in place, for example a rating that updates, breaks the BST property silently. Delete the old key and insert the new one.

## Common mistakes

- **Checking only parent and child in validation:** a node can satisfy its parent and still violate an ancestor. Pass down a (lo, hi) range.
- **Forgetting to return the new subtree root:** in recursive insert and delete, writing `delete(root.left, key)` without assigning to `root.left` loses the change. Always assign the result back.
- **Using 0 or a fixed number as "no bound":** it breaks when keys are negative, very large or strings. Use `None` and check it explicitly.
- **Assuming O(log n) without balance:** a plain BST is O(log n) only on friendly input. State O(h) and explain when h is log n.
- **Deleting the successor with a full search from the root:** it still works, but searching only the right subtree is simpler and avoids a second root-to-leaf walk.

## In an interview

BST questions are frequent: validate a BST, kth smallest key, lowest common ancestor in a BST, convert a sorted array to a balanced BST, delete a node, and range sum or range listing.

A strong answer states the BST property and uses it to prune, says O(h) and explains that h is log n only when balanced, handles all three delete cases, and tests with a leaf, a one-child node, a two-child node and the root.

Likely follow-ups:

- **"How do you find the kth smallest key?"** In-order traversal that stops after k nodes, O(h + k). If the question repeats, store subtree sizes in each node so you can descend directly in O(h).
- **"What if inserts arrive sorted?"** A plain BST degenerates into a chain. Use a self-balancing tree, or build a balanced tree from the sorted array by always taking the middle element as the root, which is O(n).
- **"Lowest common ancestor of two keys in a BST?"** Walk from the root. If both keys are smaller, go left; if both larger, go right; otherwise the current node splits them and is the answer. O(h) time, O(1) space.

## Practice

1. Build a height-balanced BST from a sorted list of n distinct keys. Give the time and the resulting height.

> [!TIP]
> **Answer:** Take the middle element as the root, then build the left half and the right half recursively from the two sublists (pass indices, not slices, to avoid copying). Every key is placed once, so the time is O(n), and the height is floor(log₂ n): for 1,000 keys, height 9.

2. In the tree built from 50, 30, 70, 20, 40, 60, 80, 45, you delete 30. Which case is it, what replaces it, and what does the in-order sequence look like afterwards?

> [!TIP]
> **Answer:** 30 has two children (20 and 40), so case 3. Its in-order successor is the minimum of its right subtree: step to 40, which has no left child, so 40 is the successor. Copy 40 into the node and delete the old 40, which has one child (45), so 45 moves up. In-order: 20, 40, 45, 50, 60, 70, 80.

3. Write a function that returns the largest key less than or equal to a target (the floor), or `None`. What is its cost?

> [!TIP]
> **Answer:** Walk from the root. If node.key equals the target, return it. If node.key is greater, go left. If it is smaller, record it as the best candidate so far and go right. Return the last candidate when you fall off. O(h) time, O(1) space with a loop.

## Recap

- The BST property: left subtree smaller, right subtree larger, at every node. In-order traversal gives sorted keys.
- Search and insert follow one root-to-leaf path: O(h). New keys always become leaves.
- Delete has three cases: leaf (unlink), one child (splice the child up), two children (copy the successor, then delete it).
- Validate with a (lo, hi) range passed down, not by comparing parent and child.
- Range queries prune whole subtrees and cost O(h + k).
- h is about log₂ n only when the tree is balanced. Sorted inserts give a chain with h = n − 1.
- AVL trees keep height at most about 1.44 log₂ n; red-black trees at most 2 log₂(n + 1). Both use rotations.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the binary search tree chapter covers search, insert and delete, and the red-black tree chapter proves the 2 log₂(n + 1) height bound.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on binary trees and AVL trees, including rotations and the height argument.
- [Guibas and Sedgewick, A dichromatic framework for balanced trees](https://doi.org/10.1109/SFCS.1978.3): the 1978 paper that introduced the red-black colouring.
- [Python docs: bisect](https://docs.python.org/3/library/bisect.html): binary search on sorted lists, the usual ordered-set substitute in Python.
