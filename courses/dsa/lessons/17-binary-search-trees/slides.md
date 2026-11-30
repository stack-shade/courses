---
title: "Binary search trees"
subtitle: "Module 4: Trees"
---

<!-- layout: title -->
# Binary search trees
Ordered data with fast inserts, deletes and range queries, if the tree stays short.

???
This lesson adds one rule to a binary tree and gets a structure that is ordered and cheap to change. We will cover search, insert, the three delete cases, validation, and why balance decides everything.

---

<!-- layout: numbers -->
# Ratings for matchmaking
- **1,000,000** player ratings
- **500,000** moves per insert in a sorted array, on average
- **About 20** steps per insert in a balanced BST
- **1,000,000** steps per insert in a degenerate BST

???
A hash set has no order, so range queries scan everything. A sorted array finds things fast but shifts half the array on every insert. A balanced search tree does both in about twenty steps. An unbalanced one can be as slow as a list.

---

<!-- layout: diagram -->
# The BST property
```mermaid
flowchart TD
    R["50"] -->|"smaller"| A["30"]
    R -->|"larger"| B["70"]
    A --> C["20"]
    A --> D["40"]
    B --> E["60"]
    B --> F["80"]
```
Left subtree smaller, right subtree larger, at every node.

???
A binary search tree is binary search frozen into pointers. Each comparison discards a whole subtree, so every operation costs one step per level, which is O of h. And an in-order walk reads the keys in sorted order.

---

<!-- layout: anim -->
# Insert 45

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

The new key lands where the search falls off the tree.

???
Compare 45 with 50 and go left. Compare with 30 and go right. Compare with 40 and go right. 40 has no right child, so 45 becomes it. Three comparisons, one per level, and no existing node moves.

---

<!-- layout: code -->
# Insert returns the subtree root
```python
def insert(root, key):
    if root is None:
        return Node(key)
    if key < root.key:
        root.left = insert(root.left, key)
    elif key > root.key:
        root.right = insert(root.right, key)
    return root
```

???
The base case builds the new leaf. Each level reassigns its child pointer to whatever the recursive call returns. Forgetting that assignment is the classic bug: the new node is created and then lost.

---

<!-- layout: section -->
# Delete
Three cases, sorted by number of children.

???
Delete is the operation that needs care. What you do depends on how many children the doomed node has.

---

<!-- layout: compare -->
# Cases 1 and 2
## Leaf
- No children depend on it
- Set the parent's pointer to `None`
- One pointer changes
## One child
- Parent points straight at the child
- Whole subtree moves up a level
- BST property still holds

???
A leaf is easy: unlink it. With one child, every key in that child's subtree already sits on the right side of the grandparent, because the same comparisons placed it there. So the grandparent can adopt the subtree directly.

---

<!-- layout: anim -->
# Case 3: two children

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

The successor is the smallest key in the right subtree.

???
Fifty has two children, so no single child can replace it. Step right to seventy, then left to sixty. Sixty has no left child, so it is the successor. Copy sixty into the root, then delete the old sixty, which is a leaf.

---

<!-- layout: code -->
# Delete in one function
```python
def delete(root, key):
    if root is None: return None
    if key < root.key:
        root.left = delete(root.left, key)
    elif key > root.key:
        root.right = delete(root.right, key)
    elif root.left is None or root.right is None:
        return root.left or root.right   # cases 1 and 2
    else:                                # case 3
        s = root.right
        while s.left: s = s.left
        root.key, root.right = s.key, delete(root.right, s.key)
    return root
```

???
The first two branches search. With at most one child, return that child, or None for a leaf. The last branch finds the successor, copies its key and deletes it from the right subtree, where it is always case one or two.

---

<!-- layout: diagram -->
# Local checks miss ancestors
```mermaid
flowchart TD
    A["50"] --> B["30"]
    A --> C["70"]
    B --> D["20"]
    B --> E["55"]
```
55 is larger than its parent 30, but sits left of 50.

???
Checking only each parent and child passes this tree, yet it is not a search tree. The fix is to pass a lower and upper bound down the recursion. Going left tightens the upper bound, going right tightens the lower bound.

---

<!-- layout: code -->
# Validate with a range
```python
def is_bst(node, lo=None, hi=None):
    if node is None:
        return True
    if (lo is not None and node.key <= lo) or \
       (hi is not None and node.key >= hi):
        return False
    return (is_bst(node.left, lo, node.key) and
            is_bst(node.right, node.key, hi))
```

???
Each node is checked once against two bounds, so this is O of n time and O of h space. Using None for no bound avoids bugs with negative numbers or string keys.

---

<!-- layout: section -->
# Balance
Every operation is O(h). What is h?

???
Everything so far costs one step per level. The question is how many levels there are, and that depends on insert order.

---

<!-- layout: bullets -->
# Sorted input builds a chain
- Insert 1, 2, 3, ... and every node is a right child
- Height becomes **n − 1**, every operation **O(n)**
- 1M sorted inserts: about **500 billion** comparisons in total
- Timestamps and auto-increment IDs arrive sorted

???
A plain search tree is only fast on friendly input. Sorted input, which is very common, turns it into a linked list. Inserting a million sorted keys does about n squared over two comparisons.

---

<!-- layout: compare -->
# Self-balancing trees
## AVL
- Child heights differ by at most 1
- Height at most about **1.44 log₂ n**
- About 29 levels for 1M keys
## Red-black
- No red-red; equal black count per path
- Height at most **2 log₂(n + 1)**
- About 40 levels for 1M keys

???
Both restructure with rotations, constant-time pointer changes that keep in-order order. AVL is stricter, so reads are a bit faster. Red-black does fewer rotations, so writes are a bit cheaper. Many standard library ordered maps use red-black trees.

---

<!-- layout: numbers -->
# Range query cost
- **O(h + k)** for k keys in range
- **About 80** node visits for 40 results in a balanced 1M tree
- **1,000,000** visits with a full in-order scan

???
To list ratings in a range, skip the left subtree when the node is already below the range and skip the right subtree when it is above. You walk two boundary paths plus the results, instead of the whole tree.

---

<!-- layout: quiz -->
# You delete a node with two children. Which key can replace it?
- Its left child's key
- The smallest key in its right subtree (correct)
- The largest key in its right subtree
- The root's key

???
The in-order successor, the minimum of the right subtree, is larger than everything on the left and smaller than everything else on the right. The left child is wrong because its own right subtree may hold larger keys. The predecessor, the maximum of the left subtree, would also work.

---

<!-- layout: recap -->
# Recap
- Left smaller, right larger, at every node
- Search, insert and delete cost O(h)
- Delete: unlink a leaf, splice one child, copy the successor
- Validate with bounds passed down
- Balanced trees keep h at O(log n): AVL and red-black

???
A search tree gives ordered data with cheap updates, but only while it stays short. Use a range passed down to validate it, know the three delete cases cold, and say O of h, not O of log n, unless the tree is balanced. Next lesson, tries, branches on characters instead of comparisons.
